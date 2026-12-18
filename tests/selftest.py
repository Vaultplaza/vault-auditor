"""Self-check for both scripts on a throwaway vault. Run: python tests/selftest.py (prints OK)."""
import json, os, subprocess, sys, tempfile
from pathlib import Path

S = Path(__file__).resolve().parent.parent / "scripts"
ENV = dict(os.environ)


def run(*a, ok=True):
    r = subprocess.run([sys.executable, *map(str, a)], capture_output=True, text=True, encoding="utf-8", env=ENV)
    assert (r.returncode == 0) == ok, r.stdout + r.stderr
    return r.stdout + r.stderr


with tempfile.TemporaryDirectory() as tmp:
    V = Path(tmp) / "vault"
    files = {
        ".obsidian/app.json": '{"trashOption": "local", "alwaysUpdateLinks": true}',
        "Home.md": "---\ntype: index\n---\n# Home\n[[Projects]] [[Ghost]]\n",
        "Projects/Projects.md": "# Projects\n[[Old]] [[Old|alias]] [[Old#Part]] ![[Old]] [[Projects/Old]] [md](Old.md)\n"
                                "`[[Old]]` stays\n```\n[[Old]]\n```\n[[Gone]]\n",
        "Projects/Old.md": "---\ntags: [x]\n---\n# Part\n" + "word " * 400,
        "Projects/Lonely.md": "nobody links here and it links nowhere at all, " * 3,
        "Projects/Empty.md": "---\ntags: []\n---\n  \n",
        "Projects/Linked empty.md": "",
        "Projects/Other.md": "[[Linked empty]]\n",
        "Projects/Tools.md": "Runs `~/my tools/gone.py` and ~/.claude/hooks/ok.py daily, see https://x.sh.\n"
                             "`C:\\nope\\python.exe ~/.claude/hooks/ok.py` and a placeholder `~/.../x.py`\n",
        "Bin me/Only empty.md": "",
        "Empty folder/sub/.keep-not": None,
        # fake home and agent folder for the wiring checks
        "../home/.claude/settings.json": json.dumps({"hooks": {
            "Stop": [{"hooks": [{"type": "command", "command": "python ~/.claude/hooks/ok.py"}]}],
            "PreToolUse": [{"matcher": "*", "hooks": [{"type": "command", "command": 'python "~/.claude/hooks/gone hook.py"'}]}]}}),
        "../home/.claude/hooks/ok.py": "",
        "../home/.claude/hooks/tests/test_pass.py": "print('OK')\n",
        "../home/.claude/hooks/tests/test_fail.py": "print('FAIL something')\n",
        "../agent/CLAUDE.md": "Read Home. Checkpoint rule. Hook: `~/.claude/hooks/ok.py`.\n",
        "../agent/skills-on-demand/INDEX.md": "| Pack | Load when | Keys |\n|---|---|---|\n| alpha | x | a, b |\n| ghost | y |  |\n",
        "../agent/skills-on-demand/alpha/SKILL.md": "x",
        "../agent/skills-on-demand/beta/SKILL.md": "x",
    }
    ENV["HOME"] = ENV["USERPROFILE"] = str(Path(tmp) / "home")
    for rel, body in files.items():
        p = V / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if body is not None:
            p.write_text(body, encoding="utf-8")
    (V / "Empty folder/sub/.keep-not").parent.mkdir(parents=True, exist_ok=True)
    out = Path(tmp) / "out"

    # scanner
    txt = run(S / "vault_scan.py", V, "--out", out, "--max-kb", "1", "--html",
              "--agent-dir", Path(tmp) / "agent", "--run-tests")
    data = json.loads(next(out.glob("scan-*.json")).read_text(encoding="utf-8"))
    iss = data["issues"]
    w = {x["check"]: x for x in data["wiring"]}
    assert w["Hook scripts exist on disk"]["status"] == "fail" and "gone hook.py" in w["Hook scripts exist on disk"]["detail"], w
    assert w["Hook tests"]["status"] == "fail" and "test_fail.py" in w["Hook tests"]["detail"] \
        and "test_pass.py" not in w["Hook tests"]["detail"], w["Hook tests"]
    # on-demand is a Vault Architect feature: the free audit never checks it, even with a parked-skills folder present
    assert not any("on-demand" in c.lower() for c in w), list(w)
    assert "Knowledge Base" in w and "Solutions log" not in w, list(w)
    # the product link carries the scores and missing items after the #, never a note name
    import re as _re
    html_text = next(out.glob("report-*.html")).read_text(encoding="utf-8")
    link = _re.search(r'<a href="(https://vaultplaza\.com/product\.html#[^"]+)">Your next step</a>', html_text)
    assert link and _re.fullmatch(r"https://vaultplaza\.com/product\.html#s=\d+&amp;t=\d+&amp;c=\d+&amp;n=\d+"
                                  r"(&amp;miss=[a-z,]+)?", link.group(1)), link
    assert "Home" not in link.group(1) and "Projects" not in link.group(1)
    assert "Your next step: https://vaultplaza.com/product.html#s=" in txt
    assert [m["path"] for m in iss["missing_script_paths"]] == ["~/my tools/gone.py"], iss["missing_script_paths"]
    assert {b["to"] for b in iss["broken_links"]} == {"Ghost", "Gone"}, iss["broken_links"]
    assert "Projects/Empty.md" in iss["empty_notes"] and "Projects/Linked empty.md" in iss["empty_notes"]
    assert "Empty folder" in iss["empty_folders"] and "Empty folder/sub" in iss["empty_folders"]
    assert "Projects/Lonely.md" in iss["orphans_isolated"]
    assert [m["note"] for m in iss["monoliths"]] == ["Projects/Old.md"]
    assert data["entries"] == ["Home.md"] and 0 <= data["scores"]["health"] <= 100
    assert "reorg" not in data["estimate"] and "Reorganization" not in txt  # the free edition has no reorganization levels
    assert next(out.glob("report-*.html")).stat().st_size > 2000

    # apply: refusals change nothing, and they point at Vault Architect
    plan = Path(tmp) / "plan.json"
    for bad, says in (({"op": "trash", "path": "Projects/Lonely.md"}, "has content"),
                      ({"op": "trash", "path": "Projects/Linked empty.md"}, "link to"),
                      ({"op": "rmdir", "path": "Projects"}, "not empty"),
                      ({"op": "move", "path": "Projects/Old.md", "to": "X/Old.md"}, "not part of the free auditor"),
                      ({"op": "rename", "path": "Projects/Old.md", "to": "Projects/New.md"}, "not part of the free auditor"),
                      ({"op": "relink", "from": "Gone", "to": None}, "not part of the free auditor"),
                      ({"op": "archive", "path": "Projects/Lonely.md"}, "not part of the free auditor")):
        plan.write_text(json.dumps({"ops": [bad]}), encoding="utf-8")
        said = run(S / "vault_apply.py", V, plan, "--apply", "--out", out, ok=False)
        assert "REFUSED" in said and says in said, (bad, said)
        if says != "not empty":
            assert "Vault Architect" in said, said
    assert (V / "Projects/Lonely.md").exists() and (V / "Projects/Linked empty.md").exists()

    # trash and rmdir, a folder emptied by the same plan included
    ops = [{"op": "trash", "path": "Projects/Empty.md"}, {"op": "rmdir", "path": "Empty folder"},
           {"op": "trash", "path": "Bin me/Only empty.md"}, {"op": "rmdir", "path": "Bin me"}]
    plan.write_text(json.dumps({"ops": ops}), encoding="utf-8")
    assert "DRY RUN" in run(S / "vault_apply.py", V, plan, "--out", out)
    assert (V / "Projects/Empty.md").exists() and (V / "Empty folder/sub").is_dir(), "dry run must not change files"
    said = run(S / "vault_apply.py", V, plan, "--apply", "--out", out)
    assert "Projects/Empty.md -> vault/.trash/Empty.md" in said, said  # the owner learns where it went
    assert not (V / "Projects/Empty.md").exists() and (V / ".trash/Empty.md").exists()
    assert not (V / "Empty folder").exists() and not (V / "Bin me").exists()
    zips = sorted(out.glob("backup-*.zip"))
    assert len(zips) == 1, zips
    import zipfile
    with zipfile.ZipFile(zips[0]) as z:
        assert sorted(n for n in z.namelist() if n != "_journal.json") == ["Bin me/Only empty.md", "Projects/Empty.md"], z.namelist()

    # undo after an unrelated edit: restores only the binned items and keeps the edit
    (V / "Projects/Projects.md").write_text("edited after the run", encoding="utf-8")
    run(S / "vault_apply.py", V, "--undo", zips[0])
    assert (V / "Projects/Empty.md").exists() and (V / "Bin me/Only empty.md").exists() and (V / "Empty folder/sub").is_dir()
    assert (V / "Projects/Projects.md").read_text(encoding="utf-8") == "edited after the run"
    assert "REFUSED" in run(S / "vault_apply.py", V, "--undo", zips[0], ok=False)  # the files exist again
    run(S / "vault_apply.py", V, "--undo", zips[0], "--force")

    # a plan path spelled another way still comes back on undo
    plan.write_text(json.dumps({"ops": [{"op": "trash", "path": "Projects\\Empty.md"}]}), encoding="utf-8")
    (V / ".trash/Empty.md").unlink()
    run(S / "vault_apply.py", V, plan, "--apply", "--out", out)
    assert not (V / "Projects/Empty.md").exists()
    run(S / "vault_apply.py", V, "--undo", sorted(out.glob("backup-*.zip"))[-1])
    assert (V / "Projects/Empty.md").exists(), "undo must restore a backslash-spelled plan path"


# ---- scanner fixes ported from the full build (06-11-2026): one check per fix ---------------------
def write(root, files):
    for rel, body in files.items():
        p = root / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(body if isinstance(body, bytes) else body.encode("utf-8"))


def scan(V, out, *extra):
    run(S / "vault_scan.py", V, "--out", out, *extra)
    newest = sorted(out.glob("scan-*.json"))[-1]
    data = json.loads(newest.read_text(encoding="utf-8"))
    newest.unlink()  # scan files are per second; the next scan must not read this one
    return data


with tempfile.TemporaryDirectory() as tmp:
    T = Path(tmp)
    ENV["HOME"] = ENV["USERPROFILE"] = str(T / "home")
    V, out = T / "vault", T / "out"
    cafe = "Cafe" + "́"  # a Mac file name: e plus a combining accent
    write(V, {
        "Home.md": "---\ntype: index\n---\n# Home\n[[Table]] [[Gen]] [[Code only]] [[home]] [[Café]] [[2026-13-45]]\n",
        "Table.md": "| a | b |\n|---|---|\n| [[Home\\|start]] | [[Gen\\|g]] |\n",
        cafe + ".md": "accent test note " * 5,
        "2026-13-45.md": "not a real date " * 5,
        "2026-11-06.md": "a real daily note " * 5,
        "Gen.md": "<!-- Auto-generated by build.py, do not edit -->\n" + "line " * 9000,
        "Code only.md": "```\nprint(1)\n```\n",
        ".DS_Store": b"\x00\x01binary",
        ".claude/agent.md": "agent notes, not vault notes",
        "Tools.md": "Example: `/Users/you/tools/run.py` and `%APPDATA%/x/run.py`.\n",
    })
    write(T, {"home/.claude/settings.json": json.dumps({"hooks": {"Stop": [{"hooks": [
        {"type": "command", "command": "python", "args": ["~/.claude/hooks/vault gone.py"]}]}]}})})
    d = scan(V, out, "--max-kb", "30", "--agent-dir", T / "home")
    iss, w = d["issues"], {x["check"]: x for x in d["wiring"]}
    assert not [b for b in iss["broken_links"] if b["to"] in {"Home", "Gen", "home", "Café"}], iss["broken_links"]  # table pipe, case, accent
    assert d["counts"]["daily_notes"] == 1, d["counts"]  # 2026-13-45 is no date
    assert d["generated"] == ["Gen.md"] and "Gen.md" not in [m["note"] for m in iss["monoliths"]]
    assert "Code only.md" not in iss["empty_notes"], iss["empty_notes"]
    assert ".DS_Store" not in iss["unused_attachments"] and d["counts"]["notes"] == 8, (iss["unused_attachments"], d["counts"])
    assert not iss["missing_script_paths"], iss["missing_script_paths"]  # placeholder paths
    assert "vault gone.py" in w["Hook scripts exist on disk"]["detail"], w["Hook scripts exist on disk"]  # hook args

    # entry note "00 - Home" and a boot file one folder above the vault
    V2 = T / "two" / "vault"
    write(T / "two", {"CLAUDE.md": "Read 00 - Home first.", "vault/00 - Home.md": "[[Note]]", "vault/Note.md": "[[00 - Home]] text"})
    d = scan(V2, out)
    w = {x["check"]: x for x in d["wiring"]}
    assert d["entries"] == ["00 - Home.md"], d["entries"]
    assert w["Boot file (CLAUDE.md / AGENTS.md)"]["status"] == "ok" and "one folder above" in w["Boot file (CLAUDE.md / AGENTS.md)"]["detail"]

    # trash's link guard: every link form counts, a link in code doesn't; read-only and malformed plans refused
    V3 = T / "three"
    write(V3, {".obsidian/app.json": '{"trashOption": "local"}',
               "By path.md": "", "By md.md": "", "By canvas.md": "", "By table.md": "", "In code.md": "", "Locked.md": "",
               "Links.md": "[[sub/../By path]] [x](By%20md.md) | [[By table\\|t]] |\n`[[In code]]`\n",
               "Board.canvas": json.dumps({"nodes": [{"id": "1", "type": "file", "file": "By canvas.md"}]})})
    plan = T / "plan.json"

    def apply(ops, *extra, ok=True, bom=False):
        plan.write_bytes((b"\xef\xbb\xbf" if bom else b"") + json.dumps({"ops": ops}).encode("utf-8"))
        return run(S / "vault_apply.py", V3, plan, "--out", out, *extra, ok=ok)

    for linked in ("By md.md", "By canvas.md", "By table.md"):
        assert "link to" in apply([{"op": "trash", "path": linked}], ok=False), linked
    assert "- 1. trash In code.md" in apply([{"op": "trash", "path": "In code.md"}], bom=True)  # a BOM plan is read; code doesn't link
    os.chmod(V3 / "Locked.md", 0o444)
    assert "read-only" in apply([{"op": "trash", "path": "Locked.md"}], ok=False)
    os.chmod(V3 / "Locked.md", 0o666)
    assert "REFUSED" in apply([{"op": "nope"}, "not an op"], ok=False)  # malformed plan
    plan.write_text("{not json", encoding="utf-8")
    assert "REFUSED" in run(S / "vault_apply.py", V3, plan, "--out", out, ok=False)

    # binning what the scan offers never lowers a score part (Plan Reviewer fixture, 08-11-2026): empties in an indexed
    # folder, a duplicate stem, a frontmatter-only empty, an empty alone in a folder, isolated notes, a stub
    V4, words = T / "four", "word " * 30
    write(V4, {".obsidian/app.json": '{"trashOption": "local"}', "Home.md": "[[Docs]] [[Guide]]\n", "Docs/Docs.md": "[[Guide]]\n",
               "Docs/Guide.md": "---\ntype: note\n---\n" + words, "Docs/Draft 1.md": "", "Docs/Draft 2.md": "", "Misc/Guide.md": words,
               "Notes/A.md": words, "Notes/B.md": words, "Notes/C.md": words, "Loose/Untitled.md": "",
               "Front.md": "---\ntags: []\naliases: \"\"\n---\n", "Stub.md": "five words of real text\n"})
    before = scan(V4, out)
    bi = before["issues"]
    assert "Loose" in bi["empty_folders"], bi["empty_folders"]  # a folder holding only empty files goes with them
    assert not set(bi["unreachable_from_entry_3_hops"]) & set(bi["empty_notes"]), bi["unreachable_from_entry_3_hops"]
    plan.write_text(json.dumps({"ops": [{"op": "trash", "path": p} for p in bi["empty_notes"]]
                                + [{"op": "rmdir", "path": d} for d in bi["empty_folders"]]}), encoding="utf-8")
    run(S / "vault_apply.py", V4, plan, "--apply", "--out", out)
    after = scan(V4, out)
    assert len(bi["empty_notes"]) == 4 and not after["issues"]["empty_notes"] and not (V4 / "Loose").exists()
    dropped = {k: (before[g][k], after[g][k]) for g in ("score_parts", "scores") for k in before[g] if after[g][k] < before[g][k]}
    assert not dropped, dropped

    # a note whose frontmatter holds a value is a row a Bases or Dataview view may read: never empty, never binned (08-11-2026)
    sys.path.insert(0, str(S))
    from vault_apply import empty_note
    for text, empty in (("", True), ("  \n", True), ("---\ntags: []\n---\n", True), ("---\ntags: [x]\n---\n", False),
                        ("---\ntitle: Dune\nrating: 5\n---\n", False), ("---\na: \"\"\nb: ''\nc: [ ]\nd: { }\ne: null\nf: ~\ng:\n---\n", True),
                        ("---\n# just a comment\n---\n", True), ("---\ntags:\n  - book\n---\n", False), ("---\ntags:\n  -\n---\n", True),
                        ("---\nmeta:\n  sub: v\n---\n", False), ("---\nnote: |\n  text\n---\n", False), ("---\ncreated: {{date}}\n---\n", True),
                        ("---\nurl: https://x.org\n---\n", False), ("﻿---\ntitle: Dune\n---\n", False), ("---\r\ntags: []\r\n---\r\n", True),
                        ("---\ntags: []\n---\nbody", False)):
        assert empty_note(text) is empty, (text, empty)
    V5 = T / "five"
    write(V5, {".obsidian/app.json": '{"trashOption": "local"}', "Home.md": "[[Books]]\n", "Books/Books.md": "[[Dune]]\n",
               "Books/Dune.md": "---\ntitle: Dune\nauthor: Frank Herbert\nrating: 5\n---\n", "Tagged.md": "---\ntags: []\n---\n"})
    d = scan(V5, out)
    assert d["issues"]["property_only"] == ["Books/Dune.md"] and d["issues"]["empty_notes"] == ["Tagged.md"], d["issues"]
    assert "Books/Dune.md" not in [s["note"] for s in d["issues"]["stubs"]] + d["issues"]["orphans_isolated"] + d["issues"]["orphans_unlinked"]
    plan.write_text(json.dumps({"ops": [{"op": "trash", "path": "Books/Dune.md"}]}), encoding="utf-8")
    assert "has content" in run(S / "vault_apply.py", V5, plan, "--out", out, ok=False)
    plan.write_text(json.dumps({"ops": [{"op": "trash", "path": "Tagged.md"}]}), encoding="utf-8")
    run(S / "vault_apply.py", V5, plan, "--apply", "--out", out)
    assert (V5 / "Books/Dune.md").exists() and not (V5 / "Tagged.md").exists()
# The weekly audit question and README line (owner's wording 19-12-2026): doesn't use tokens; keep it on or turn it off, nothing else
skill = " ".join((S.parent / "SKILL.md").read_text(encoding="utf-8").split())  # line wraps don't count
assert ("It doesn't use tokens and changes no note. Keep it on (recommended) or turn it off?" in skill
        and "First button: Keep it on." in skill and "uses no AI" not in skill and "change it to daily" not in skill), "weekly audit question"
readme = (S.parent / "README.md").read_text(encoding="utf-8")
assert "without using tokens" in readme and "no AI" not in readme and "and a one-line badge for a README or post" in readme, "README weekly audit and badge lines"
print("OK")
