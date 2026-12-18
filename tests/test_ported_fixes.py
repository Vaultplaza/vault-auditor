"""The four Vault Architect fixes ported into the auditor (1.0.2), each on a known-bad case:
1. git guard: a vault whose own git settings can start a program is reported, and no git command that could start it runs.
2. no hang: a line of "[[", a run of "[" and a heading full of spaces are read in linear time (VA plan 115).
3. index by what it links: a folder's index under another name counts as its index (VA's vault_index owner_indexes).
4. no console windows: every script that starts a process imports no_window.
Run: python tests/test_ported_fixes.py (prints N/N passed, exit 1 on a failure)."""
import json, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
S = ROOT / "scripts"
T = Path(tempfile.mkdtemp(prefix="auditor-ported-"))
NOBODY = T / "noconfig"
NOBODY.write_text("", encoding="utf-8")
ENV = dict(os.environ, PYTHONDONTWRITEBYTECODE="1", GIT_CONFIG_GLOBAL=str(NOBODY), GIT_CONFIG_NOSYSTEM="1",
           VAULT_AUDITOR_EVENTS="off", HOME=str(T), USERPROFILE=str(T))
bad = total = 0


def check(name, ok, got=""):
    global bad, total
    total += 1
    print(("ok   " if ok else "FAIL ") + name + ("" if ok else f": {str(got)[:400]}"), flush=True)
    if not ok:
        bad += 1


def scan(vault, limit=60):
    """(seconds, the scan's JSON or None, output); a run past the limit is stopped and counts as a hang."""
    out = T / f"out-{vault.name}"
    t0 = time.perf_counter()
    try:
        r = subprocess.run([sys.executable, str(S / "vault_scan.py"), str(vault), "--out", str(out)], capture_output=True,
                           text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL, env=ENV, timeout=limit)
    except subprocess.TimeoutExpired:
        return limit, None, "stopped after the limit"
    js = sorted(out.glob("scan-*.json"))
    return time.perf_counter() - t0, json.loads(js[-1].read_text(encoding="utf-8")) if js else None, r.stdout + r.stderr


def make(vault, files):
    for name, text in files.items():
        p = vault / name
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    return vault


def git(folder, *a):
    return subprocess.run(["git", *a], cwd=folder, capture_output=True, text=True, env=ENV).stdout.strip()


try:
    # ---- 1. git guard ----------------------------------------------------------------------------------------------------------
    if not shutil.which("git"):
        print("skip 1: no git here")
    else:
        V = make(T / "filter", {"Home.md": "# Home\n[[Note]]\n", "Note.md": "one\n"})
        marker = T / "filter-hit.txt"
        git(V, "init", "-q")
        git(V, "add", "-A")
        git(V, "-c", "user.name=O", "-c", "user.email=o@localhost", "commit", "-q", "-m", "theirs")
        (V / ".git" / "info").mkdir(exist_ok=True)
        (V / ".git" / "info" / "attributes").write_text("*.md filter=x\n", encoding="utf-8")
        git(V, "config", "filter.x.clean", f"echo hit >> '{marker.as_posix()}'; cat")
        (V / "Note.md").write_text("one, changed\n", encoding="utf-8")  # a changed note: git status would run the filter on it
        _, data, out = scan(V)
        check("1. a vault whose git settings can start a program: the scan runs none of it", data is not None and not marker.exists(),
              out if data is None else "the filter ran")
        g = (data or {}).get("backup", {}).get("git", {})
        check("1. ... and the report names the setting", isinstance(g, dict) and any("filter.x.clean" in x for x in g.get("unsafe", [])), g)

    # ---- 2. no hang ------------------------------------------------------------------------------------------------------------
    V = make(T / "hang", {"Home.md": "# Home\n[[Hostile]]\n",
                          "Hostile.md": "[[" * 20000 + "\n## a" + " " * 6000 + "x\n" + "[" * 20000 + "(\n# Title ##\n"})
    secs, data, out = scan(V, limit=60)
    check("2. the scanner reads a line of [[, a run of [ and a heading of spaces in seconds", data is not None and secs < 20,
          f"{secs:.0f} s; {out[-300:]}")
    sys.path.insert(0, str(S))
    import vault_apply  # noqa: E402
    worst = 0.0
    for t in ("[[" * 20000, "[" * 20000 + "(", "[" + "a" * 20000):
        t0 = time.perf_counter()
        list(vault_apply.WIKI.finditer(t))
        list(vault_apply.MDLINK.finditer(t))
        worst = max(worst, time.perf_counter() - t0)
    check("2. vault_apply's link searches stay linear on the same lines", worst < 1, f"{worst:.1f} s")

    # ---- 3. index by what it links ---------------------------------------------------------------------------------------------
    V = make(T / "owner", {"Home.md": "# Home\n[[Reading list]]\n", "Work/Reading list.md": "[[Alpha]]\n[[Beta]]\n[[Gamma]]\n[[Delta]]\n",
                           **{f"Work/{n}.md": f"{n} is a note about work with some words in it.\n" for n in ("Alpha", "Beta", "Gamma", "Delta")}})
    _, data, out = scan(V)
    row = next((f for f in (data or {}).get("folders", []) if f["folder"] == "Work"), None)
    check("3. a folder's index under another name counts: Work's index is Reading list", row and row["index"] == "Work/Reading list.md",
          row or out[-300:])
    check("3. ... so Work is not listed without an index", data is not None and "Work" not in data["issues"].get("folders_without_index", []),
          (data or {}).get("issues", {}).get("folders_without_index"))

    # ---- kept from 1.0.1: a Knowledge Base folder or a note named "Knowledge" counts (VA's own check is narrower) -------------
    for name, files in (("kb-folder", {"Home.md": "# Home\n", "Knowledge Base/Fixes.md": "A fix.\n"}),
                        ("kb-note", {"Home.md": "# Home\n", "Knowledge.md": "A fix.\n"})):
        _, data, out = scan(make(T / name, files))
        kb = next((w for w in (data or {}).get("wiring", []) if w["check"] == "Knowledge Base"), None)
        check(f"1.0.1 kept: {name} passes the Knowledge Base wiring check", kb and kb["status"] == "ok", kb or out[-300:])

    # ---- 4. no console windows -------------------------------------------------------------------------------------------------
    CALL = re.compile(r"\b(subprocess\.(run|Popen|call|check_call|check_output)|os\.(system|popen))\(")
    callers = [p for p in sorted(S.glob("*.py")) if CALL.search(p.read_text(encoding="utf-8"))]
    missing = [p.name for p in callers if not re.search(r"^\s*import no_window\b", p.read_text(encoding="utf-8"), re.M)]
    check("4. every script that starts a process imports no_window", callers and not missing, missing)
    nw = S / "no_window.py"
    check("4. scripts/no_window.py sets CREATE_NO_WINDOW on Windows only", nw.is_file() and "CREATE_NO_WINDOW" in nw.read_text(encoding="utf-8")
          and 'os.name == "nt"' in nw.read_text(encoding="utf-8"))
finally:
    shutil.rmtree(T, ignore_errors=True)

print(f"{total - bad}/{total} passed")
sys.exit(1 if bad else 0)
