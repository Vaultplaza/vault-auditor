"""Event log: scan, bin and undo leave one fact line each, never a path, a note name or a message. Run: python tests/test_event_log.py (prints OK)."""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path

S = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(S))
import event_log

SECRET = "zebracanary"  # planted in note names, folder names and the vault name: must never reach the log
bad = 0


def check(name, cond, info=""):
    global bad
    bad += not cond
    if not cond:
        print("FAIL", name, info)


def run(*a, ok=True, env=None):
    r = subprocess.run([sys.executable, *map(str, a)], capture_output=True, text=True, encoding="utf-8",
                       env=dict(os.environ, **(env or {})))
    check(f"exit {'0' if ok else 'not 0'}: {a[0].name}", (r.returncode == 0) == ok, r.stdout + r.stderr)
    return r.stdout + r.stderr


def lines(out):
    p = out / "events.jsonl"
    return [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines()] if p.exists() else []


with tempfile.TemporaryDirectory() as tmp:
    T = Path(tmp)
    os.environ.pop("VAULT_AUDITOR_EVENTS", None)

    # the writer: one line, never raises, prunes once a day
    out = T / "w"
    event_log.event(out, "scan", notes=3)
    row = lines(out)[0]
    check("writer: t, session, ev and fields", list(row) == ["t", "session", "ev", "notes"] and row["ev"] == "scan" and row["notes"] == 3, row)
    blocker = T / "afile"
    blocker.write_text("x", encoding="utf-8")
    try:
        event_log.event(blocker / "sub", "scan", notes=1)  # the folder can't be made: a file is in the way
        check("writer: a folder it can't make doesn't raise", True)
    except Exception as e:
        check("writer: a folder it can't make doesn't raise", False, repr(e))
    old = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - 100 * 86400))
    (out / "events.jsonl").write_text(json.dumps({"t": old, "session": "s", "ev": "scan"}) + "\n", encoding="utf-8")
    (out / "events.pruned").unlink()
    event_log.event(out, "undo", files=0)
    check("writer: lines older than 90 days pruned", [r["ev"] for r in lines(out)] == ["undo"], lines(out))
    check("writer: prune marker written", (out / "events.pruned").exists())

    # a throwaway vault with the secret in every name
    V, out = T / f"vault-{SECRET}", T / "out"
    for rel, text in {".obsidian/app.json": '{"trashOption": "local"}', "Home.md": f"[[{SECRET} note]]\n",
                      f"{SECRET} note.md": "real words " * 20, f"{SECRET} empty.md": "", f"Linked {SECRET}.md": "",
                      "Other.md": f"[[Linked {SECRET}]]\n", f"{SECRET} dir/.keep": None}.items():
        p = V / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        if text is not None:
            p.write_text(text, encoding="utf-8")
    plan = T / "plan.json"

    def apply(ops, *extra, ok=True):
        plan.write_text(json.dumps({"ops": ops}), encoding="utf-8")
        return run(S / "vault_apply.py", V, plan, "--out", out, *extra, ok=ok)

    run(S / "vault_scan.py", V, "--out", out)
    ev = lines(out)
    check("scan: one line", [r["ev"] for r in ev] == ["scan"], ev)
    check("scan: counts only, all numbers", ev and ev[-1]["notes"] == 5 and all(isinstance(v, int) for k, v in ev[-1].items() if k not in ("t", "session", "ev")), ev)

    apply([{"op": "trash", "path": f"{SECRET} note.md"}], ok=False)
    apply([{"op": "trash", "path": f"Linked {SECRET}.md"}], "--apply", ok=False)
    apply([{"op": "archive", "path": f"{SECRET} note.md"}], ok=False)
    plan.write_text("{not json", encoding="utf-8")
    run(S / "vault_apply.py", V, plan, "--out", out, ok=False)
    apply([{"op": "trash", "path": f"{SECRET} empty.md"}])  # a dry run bins nothing: no line
    out_apply = apply([{"op": "trash", "path": f"{SECRET} empty.md"}, {"op": "rmdir", "path": f"{SECRET} dir"}], "--apply")
    bins = [r for r in lines(out) if r["ev"] == "bin"]
    check("bin: refused with the reason kind, dry run silent, done with counts",
          [(r["result"], r.get("reason"), r.get("apply")) for r in bins] == [("refused", "content", False), ("refused", "linked", True),
                                                                              ("refused", "not free", False), ("refused", "bad plan", False),
                                                                              ("done", None, True)], bins)
    check("bin done: trash and rmdir counts", bins and bins[-1].get("trash") == 1 and bins[-1].get("rmdir") == 1, bins[-1:])

    zpath = next(out.glob("backup-*.zip"))
    run(S / "vault_apply.py", V, "--undo", zpath)
    run(S / "vault_apply.py", V, "--undo", zpath, ok=False)  # the file is back: refused
    undos = [r for r in lines(out) if r["ev"] == "undo"]
    check("undo: done with counts, then refused", [(r["result"], r.get("files"), r.get("folders")) for r in undos] == [("done", 1, 1), ("refused", 1, None)], undos)

    text = (out / "events.jsonl").read_text(encoding="utf-8")
    check("no name, path or message in any line", SECRET not in text and "\\" not in text and "/" not in text.replace('"t": ', ""), text[:400])

    # off switch
    out2 = T / "off"
    run(S / "vault_scan.py", V, "--out", out2, env={"VAULT_AUDITOR_EVENTS": "off"})
    check("off switch: no log written", not (out2 / "events.jsonl").exists())

print("OK" if not bad else f"{bad} FAILED")
sys.exit(1 if bad else 0)
