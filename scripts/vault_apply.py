#!/usr/bin/env python3
r"""Vault Auditor apply: bin the safe items from an approved plan. Dry run unless --apply.

plan.json = {"ops": [ ... ]}, executed in order:
  {"op": "trash", "path": P}   empty note, 0-byte file or empty default "Untitled" file, and nothing may link to it
  {"op": "rmdir", "path": P}   empty folder; removed, not binned (undo recreates it)
Paths are relative to the vault, with forward slashes. Anything with content, anything something links
to and every other change is refused: list it for Vault Architect. Binning follows Obsidian's own
trash setting (system bin, or <vault>/.trash when set to local).

Before --apply touches anything, the files the plan bins are zipped to <out>/backup-<timestamp>.zip
with a journal. Undo restores those files and folders and nothing else:
  python vault_apply.py <vault> --undo <backup.zip> [--force]
Undo refuses when a file of that name exists again; --force only on the user's word, since it replaces it.
The copy in the bin stays where it is.

  python vault_apply.py <vault> plan.json [--apply] [--out DIR]
"""
import argparse, datetime as dt, json, os, re, shutil, subprocess, sys, unicodedata, zipfile
from pathlib import Path
from urllib.parse import unquote

import event_log
import no_window  # noqa: F401: its children (the Recycle Bin's powershell) get no console window

SKIP_DIRS = {".obsidian", ".trash", ".git", ".claude", ".vault-architect", "node_modules"}
CODE = re.compile(r"(```.*?```|~~~.*?~~~|`[^`\n]*`)", re.S)
# No part may run past a "[" (as Vault Architect since its plan 115): each try stops at the next "[", so a line of [[ or [ stays linear.
WIKI = re.compile(r"(!?\[\[)([^\[\]\|#\^\n]+?)((?:#[^\[\]\|\n]*?)?)((?:\\?\|[^\[\]\n]*)?)(\]\])")  # \| is the alias pipe inside a table
MDLINK = re.compile(r"(\[[^\[\]\n]*\]\()([^)\s\[]+)(\))")  # a target holding "[" is no longer read as a link
FM = re.compile(r"\A﻿?---[ \t]*\r?\n.*?\r?\n---[ \t]*(?:\r?\n|\Z)", re.S)
NOVALUE = re.compile(r'^(?:""|\'\'|\[\s*\]|\{\s*\}|null|~|\{\{.*\}\}|<%.*%>)?$', re.I)  # what YAML reads as nothing, plus a raw template placeholder


def fm_has_value(block):
    """True when a frontmatter block holds a value: a key with a non-empty scalar, a list item, or a nested key."""
    for line in block.splitlines():
        s = line.strip()
        if not s or s.startswith("#") or s == "---":
            continue
        if s.startswith("-"):
            if s[1:].strip():
                return True
            continue
        key, sep, val = s.partition(":")
        if sep and not NOVALUE.match(val.split(" #")[0].strip()):
            return True
    return False


def empty_note(text):
    """No body and no property with a value. `tags: []` alone is empty; `title: Dune` is a row a Bases or Dataview view may read.
    Used by trash here and by vault_scan.py, so both answer alike."""
    m = FM.match(text)
    body = text[m.end():] if m else text
    return not body.strip() and not (m and fm_has_value(m.group(0)))
ARCHIVE = re.compile(r"^(\d+\s*[-_. ]\s*)?_?(archives?|archief)$", re.I)  # used by vault_scan.py
JOURNAL = "_journal.json"
FOR_VA = "list it for Vault Architect"


class PlanError(Exception):
    pass


# the event log's reason kind for a refusal, from the message's own words (the message itself is never logged)
REASONS = [("outside the vault", "outside"), ("missing:", "missing"), ("has content", "content"), ("link to", "linked"),
           ("read-only", "read-only"), ("not a folder", "not a folder"), ("folder not empty", "not empty"),
           ("not part of the free auditor", "not free"), ("unknown op", "unknown op")]


def reason(e):
    return next((k for s, k in REASONS if isinstance(e, PlanError) and s in str(e)), "bad plan")


def outside_code(text, fn):
    """Apply fn to the parts of text that are not code, the way Obsidian ignores links in code."""
    return "".join(part if i % 2 else fn(part) for i, part in enumerate(CODE.split(text)))


def fold(name):
    """A name to compare: any case, and a Mac file name's split é equals a link's whole é."""
    return unicodedata.normalize("NFC", name).lower()


class Vault:
    def __init__(self, root):
        self.V = root
        self.texts = {}
        for r, ds, fs in os.walk(root):
            ds[:] = [d for d in ds if d not in SKIP_DIRS]
            for f in fs:
                p = Path(r) / f
                if p.suffix.lower() in {".md", ".canvas"}:
                    with open(p, encoding="utf-8", errors="surrogateescape", newline="") as note:
                        self.texts[p] = note.read()
        self.locked = {p for p in self.texts if not os.access(p, os.W_OK)}
        self.removed_dirs, self.binned = [], []  # what actually ran: a failure mid-plan leaves the rest out of undo
        self.gone = set()  # binned earlier in this plan: a dry run bins nothing, and a later rmdir must still pass it

    def path(self, rel):
        p = (self.V / rel).resolve()
        if self.V not in p.parents:
            raise PlanError(f"outside the vault: {rel}")
        return p

    def rel(self, p):
        return p.relative_to(self.V).as_posix()

    def stems(self, stem):
        return [p for p in self.texts if p.suffix.lower() == ".md" and fold(p.stem) == fold(stem)]

    def inbound(self, target):
        """Notes linking to target by bare name, path, markdown link or canvas card."""
        return [p for p, t in self.texts.items() if p != target and self.links_to(p, t, target)]

    def _wiki_hit(self, target, old):
        """Does this wikilink target resolve to old (a Path)?"""
        is_md = old.suffix.lower() == ".md"
        low = fold(unquote(target).replace("\\", "/"))
        low = low[:-3] if low.endswith(".md") else low
        if "/" in low:
            key = fold(self.rel(old)[: -len(old.suffix)]) if is_md else fold(self.rel(old))
            return key == low.lstrip("./") or key.endswith("/" + low.lstrip("./"))
        return low in {fold(old.stem), fold(old.name)} and (len(self.stems(old.stem)) <= 1 if is_md else True)  # name first: stems walks every note

    def links_to(self, src, text, old):
        """Number of links in text (from note src) that resolve to old (a Path)."""
        if src.suffix.lower() == ".canvas":
            try:
                data = json.loads(text or "{}")
            except ValueError:
                return 0
            return sum(1 for node in data.get("nodes", [])
                       if node.get("type") == "file" and (self.V / node.get("file", "")).resolve() == old)
        n = [0]

        def md_hit(raw):
            if re.match(r"^[a-z][a-z0-9+.-]*:|^#|^<", raw, re.I):
                return False
            dec = unquote(raw.partition("#")[0])
            return any((base / dec).resolve() == old for base in (src.parent, self.V))

        def fn(part):
            n[0] += sum(1 for m in WIKI.finditer(part) if self._wiki_hit(m.group(2).strip(), old))
            n[0] += sum(1 for m in MDLINK.finditer(part) if md_hit(m.group(2)))
            return part

        outside_code(text, fn)
        return n[0]

    def op(self, o, apply):
        kind = o.get("op")
        if kind == "trash":
            p = self.path(o["path"])
            if not p.is_file():
                raise PlanError(f"missing: {o['path']}")
            text = p.read_text(encoding="utf-8", errors="replace") if p.suffix.lower() == ".md" else ""
            if p.stat().st_size and (p.suffix.lower() != ".md" or not empty_note(text)):
                raise PlanError(f"has content, {FOR_VA}: {o['path']}")
            links = self.inbound(p)
            if links:
                raise PlanError(f"{len(links)} file(s) link to {o['path']}, {FOR_VA}: "
                                + ", ".join(self.rel(x) for x in links[:5]))
            if p in self.locked:
                raise PlanError(f"read-only, that's the owner's call: leave it out of the plan and ask them: {o['path']}")
            said = f"trash {o['path']}"
            if apply:
                said += " -> " + send_to_trash(p, self.V)
                self.binned.append(self.rel(p))  # the zip's spelling, whatever the plan wrote
            self.texts.pop(p, None)
            self.gone.add(p)
            return said
        if kind == "rmdir":
            p = self.path(o["path"])
            if not p.is_dir():
                raise PlanError(f"not a folder: {o['path']}")
            if any(f.is_file() and f not in self.gone for f in p.rglob("*")):
                raise PlanError(f"folder not empty: {o['path']}")
            if apply:
                for d in sorted((x for x in p.rglob("*") if x.is_dir()), key=lambda x: -len(x.parts)):
                    d.rmdir()
                    self.removed_dirs.append(self.rel(d))  # undo recreates every level, not only the top
                p.rmdir()
                self.removed_dirs.append(o["path"])
            return f"rmdir {o['path']}"
        if kind in {"archive", "move", "rename", "relink", "split", "merge"}:
            raise PlanError(f"{kind} is not part of the free auditor, {FOR_VA}: {o}")
        raise PlanError(f"unknown op: {o}")


def send_to_trash(p, vault):
    """Obsidian's own setting decides: 'local' = <vault>/.trash, otherwise the system bin. Returns where it went."""
    try:
        opt = json.loads((vault / ".obsidian" / "app.json").read_text(encoding="utf-8")).get("trashOption", "system")
    except (OSError, ValueError):
        opt = "system"
    if opt != "local":
        try:
            from send2trash import send2trash
            send2trash(str(p))
            return "the system bin"
        except ImportError:
            pass
        if sys.platform == "win32":
            ps = ("Add-Type -AssemblyName Microsoft.VisualBasic; [Microsoft.VisualBasic.FileIO.FileSystem]::"
                  "DeleteFile($env:VA_PATH, 'OnlyErrorDialogs', 'SendToRecycleBin')")
            r = subprocess.run(["powershell", "-NoProfile", "-Command", ps], env={**os.environ, "VA_PATH": str(p)})
            if r.returncode == 0 and not p.exists():
                return "the system bin"
    dst = vault / ".trash" / p.name
    dst.parent.mkdir(exist_ok=True)
    i = 1
    while dst.exists():
        dst, i = dst.with_name(f"{p.stem} {i}{p.suffix}"), i + 1
    shutil.move(str(p), str(dst))
    return vault.name + "/" + dst.relative_to(vault).as_posix()


def backup(vault, plan, out):
    """Zip only the files this plan bins: undo then touches nothing else in the vault."""
    out.mkdir(parents=True, exist_ok=True)
    zpath = out / f"backup-{dt.datetime.now():%Y-%m-%d_%H%M%S_%f}.zip"  # two runs in one second must not share a zip
    named = {vault.path(o["path"]) for o in plan["ops"] if o.get("op") == "trash" and vault.path(o["path"]).is_file()}
    with zipfile.ZipFile(zpath, "w", zipfile.ZIP_DEFLATED) as z:
        for p in named:
            z.write(p, vault.rel(p))
    return zpath


def undo(V, zpath, force=False):
    with zipfile.ZipFile(zpath) as z:
        journal = json.loads(z.read(JOURNAL))
        names = [n for n in z.namelist() if n != JOURNAL and n in journal["binned"]]
        back = [n for n in names if (V / n).exists()]
        if back and not force:
            event_log.event(zpath.parent, "undo", result="refused", files=len(back))
            sys.exit(f"REFUSED, nothing changed: {len(back)} file(s) of the same name exist again, and undo would replace them:\n"
                     + "\n".join(f"  {n}" for n in back[:15]) + "\nRename or copy them out first, or add --force on the user's word.")
        for d in journal["removed_dirs"]:
            (V / d).mkdir(parents=True, exist_ok=True)
        z.extractall(V, names)
    event_log.event(zpath.parent, "undo", result="done", files=len(names), folders=len(journal["removed_dirs"]), force=force)
    print(f"restored {len(names)} file(s) and {len(journal['removed_dirs'])} folder(s) from {zpath}; "
          "the copies in the bin stay there")


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("vault")
    a.add_argument("plan", nargs="?")
    a.add_argument("--apply", action="store_true")
    a.add_argument("--undo")
    a.add_argument("--force", action="store_true")
    a.add_argument("--out")
    args = a.parse_args()
    V = Path(args.vault).resolve()
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass
    if args.undo:
        return undo(V, Path(args.undo), args.force)
    if not args.plan:
        sys.exit("give a plan.json, or --undo backup.zip")
    out = Path(args.out).resolve() if args.out else V.parent / ".vault-architect" / V.name
    refused = lambda kind: event_log.event(out, "bin", result="refused", reason=kind, apply=args.apply)
    try:
        plan = json.loads(Path(args.plan).read_text(encoding="utf-8-sig"))  # -sig: PowerShell 5.1 writes a BOM
    except (OSError, ValueError) as e:
        refused("bad plan")
        sys.exit(f"PLAN REFUSED, nothing changed: can't read it as JSON: {e}")
    if not isinstance(plan, dict) or not isinstance(plan.get("ops"), list) or not all(isinstance(o, dict) for o in plan["ops"]):
        refused("bad plan")
        sys.exit('PLAN REFUSED, nothing changed: a plan is {"ops": [{"op": ...}, ...]}. Format: vault_apply.py --help')

    # dry run first, always: one bad op stops the whole plan before anything changes
    dry = Vault(V)
    try:
        lines = [dry.op(o, apply=False) for o in plan["ops"]]
    except (PlanError, KeyError, TypeError) as e:
        refused(reason(e))
        sys.exit(f"PLAN REFUSED, nothing changed: {e}")
    print(("APPLY" if args.apply else "DRY RUN") + f" ({len(lines)} ops)")
    print("\n".join(f"- {i}. {line}" for i, line in enumerate(lines, 1)))
    if not args.apply:
        print("\nNothing changed. Re-run with --apply once this plan is approved.")
        return
    real = Vault(V)
    zpath = backup(real, plan, out)
    try:
        for o in plan["ops"]:
            print("done: " + real.op(o, apply=True))
    finally:
        with zipfile.ZipFile(zpath, "a") as z:
            z.writestr(JOURNAL, json.dumps({"ops": plan["ops"], "binned": real.binned, "removed_dirs": real.removed_dirs},
                                           indent=1))
    event_log.event(out, "bin", result="done", apply=True, trash=len(real.binned),
                    rmdir=sum(1 for o in plan["ops"] if o.get("op") == "rmdir"))
    print(f"\nDone. Backup and undo journal: {zpath}")


if __name__ == "__main__":
    main()
