"""Scheduled audit: on (weekly by default), daily and monthly, off, status, and a run that changes no note.
schtasks is stubbed (VP_SCHTASKS), so no task is added to this PC. Usage: python tests/test_audit_schedule.py [scripts folder]"""
import json, os, shutil, subprocess, sys, tempfile
from pathlib import Path

SCRIPTS = Path(sys.argv[1] if len(sys.argv) > 1 else Path(__file__).resolve().parent.parent / "scripts").resolve()
ok = fails = 0


def check(name, cond, info=""):
    global ok, fails
    ok, fails = ok + bool(cond), fails + (not cond)
    print(("ok   " if cond else "FAIL ") + name + ("" if cond else f": {str(info)[:400]}"))


STUB = r'''import json, os, shutil, sys
from pathlib import Path
d = Path(os.environ["STUB_DIR"])
calls = d / "calls.jsonl"
with open(calls, "a", encoding="utf-8") as f:
    f.write(json.dumps(sys.argv[1:]) + "\n")
if "/XML" in sys.argv:
    shutil.copy(sys.argv[sys.argv.index("/XML") + 1], d / "task.xml")
    (d / "on").write_text("1")
if "/Delete" in sys.argv:
    (d / "on").unlink(missing_ok=True)
if "/Query" in sys.argv and not (d / "on").exists():
    sys.exit(1)
'''

with tempfile.TemporaryDirectory() as tmp:
    tmp = Path(tmp)
    stub_dir = tmp / "stub"
    stub_dir.mkdir()
    (stub_dir / "schtasks_stub.py").write_text(STUB, encoding="utf-8")
    vault = tmp / "My Vault"
    (vault / "Projects").mkdir(parents=True)
    (vault / "Home.md").write_text("# Home\n\n[[Plan]] and [[Gone]]\n", encoding="utf-8")
    (vault / "Projects" / "Plan.md").write_text("# Plan\n\nSome words about the plan to keep it from being a stub note.\n", encoding="utf-8")
    before = {p: p.read_bytes() for p in vault.rglob("*") if p.is_file()}
    env = dict(os.environ, VP_SCHTASKS=str(stub_dir / "schtasks_stub.py"), STUB_DIR=str(stub_dir),
               VAULT_AUDITOR_EVENTS="off", VA_EVENTS="off")

    def sched(*a):
        r = subprocess.run([sys.executable, str(SCRIPTS / "audit_schedule.py"), *a], capture_output=True, text=True,
                           errors="replace", env=env)
        return r.returncode, r.stdout + r.stderr

    def calls():
        f = stub_dir / "calls.jsonl"
        return [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()] if f.exists() else []

    out = tmp / ".vault-architect" / "My Vault"
    code, txt = sched("status", str(vault))
    check("status before setup: not set up yet (the skill asks then)", "not set up yet" in txt, txt)
    code, txt = sched("on", str(vault), "--", "--agent-dir", str(tmp))
    check("on: exit 0 and says weekly", code == 0 and "on, weekly" in txt, txt)
    xml = (stub_dir / "task.xml").read_text(encoding="utf-16") if (stub_dir / "task.xml").exists() else ""
    check("on: weekly by default", "<ScheduleByWeek>" in xml, xml[:300])
    check("on: hidden, no admin, catches up a missed run",
          "<Hidden>true</Hidden>" in xml and "LeastPrivilege" in xml and "<StartWhenAvailable>true" in xml, xml[:300])
    check("on: the task runs this script's run step on this vault", "audit_schedule.py" in xml and " run " in xml
          and "My Vault" in xml, xml[-400:])
    check("on: the task is named after the product and the vault",
          any("/TN" in c and "audit (My Vault)" in c[c.index("/TN") + 1] for c in calls()), calls())
    s = json.loads((out / "schedule.json").read_text(encoding="utf-8")) if (out / "schedule.json").exists() else {}
    check("on: keeps the scan flags for the runs", s.get("scan_args") == ["--agent-dir", str(tmp)] and s.get("every") == "weekly", s)
    code, txt = sched("status", str(vault))
    check("status: on, weekly", "on, weekly" in txt, txt)

    sched("on", str(vault), "--every", "daily")
    xml = (stub_dir / "task.xml").read_text(encoding="utf-16")
    check("change to daily", "<ScheduleByDay>" in xml and "<ScheduleByWeek>" not in xml, xml[:300])
    s = json.loads((out / "schedule.json").read_text(encoding="utf-8"))
    check("a change of interval keeps the scan flags", s["scan_args"] == ["--agent-dir", str(tmp)] and s["every"] == "daily", s)
    sched("on", str(vault), "--every", "monthly")
    xml = (stub_dir / "task.xml").read_text(encoding="utf-16")
    check("change to monthly", "<ScheduleByMonth>" in xml, xml[:300])
    code, txt = sched("on", str(vault), "--every", "hourly")
    check("a wrong interval is refused", code != 0 and "REFUSED" in txt, txt)

    code, txt = sched("run", str(vault))
    log = out / "audits.jsonl"
    check("run: exit 0, an audit is logged", code == 0 and log.exists() and len(log.read_text(encoding="utf-8").splitlines()) == 1,
          txt + (out / "schedule.log").read_text(encoding="utf-8") if (out / "schedule.log").exists() else txt)
    check("run: the report is refreshed", (out / "audit-report.html").exists(), sorted(p.name for p in out.iterdir()) if out.exists() else "")
    sched("run", str(vault))
    check("run twice: two audits logged", log.exists() and len(log.read_text(encoding="utf-8").splitlines()) == 2)
    after = {p: p.read_bytes() for p in vault.rglob("*") if p.is_file()}
    check("run changes no note and adds nothing to the vault", after == before, set(after) ^ set(before))

    code, txt = sched("off", str(vault))
    s = json.loads((out / "schedule.json").read_text(encoding="utf-8")) if (out / "schedule.json").exists() else {}
    check("off: exit 0, task deleted, off is kept so the question is not asked again",
          code == 0 and "off" in txt and any("/Delete" in c for c in calls()) and s.get("every") == "off", (txt, s))
    code, txt = sched("status", str(vault))
    check("status after off: off", "off." in txt, txt)

    env["VP_SCHTASKS"] = str(stub_dir / "missing.py")
    code, txt = sched("on", str(vault))
    s = json.loads((out / "schedule.json").read_text(encoding="utf-8"))
    check("a failed schtasks is reported and changes nothing", code != 0 and "REFUSED" in txt and s.get("every") == "off", (txt, s))

print(f"{ok}/{ok + fails} passed")
sys.exit(1 if fails else 0)
