# Generated from Vault Architect: the next release overwrites changes made here.
#!/usr/bin/env python3
"""Scheduled audit: a Windows task that audits the vault by itself (scan plus score card, no AI, no tokens).
On by default, weekly; the setup asks once whether to keep it, change it or turn it off. A run changes no note:
it only adds a scan and a line in the audit log next to the scans, and refreshes the report.

  python audit_schedule.py on     "<vault>" [--every daily|weekly|monthly] [-- <vault_scan.py flags>]
  python audit_schedule.py off    "<vault>"
  python audit_schedule.py status "<vault>"
  python audit_schedule.py run    "<vault>"     (what the task runs)

The scan flags (such as --agent-dir) are kept in schedule.json in the scan folder, so each run audits the vault
the way the last manual audit did. Tests stub schtasks with VP_SCHTASKS, so no task is added to the test PC."""
import datetime as dt, json, os, re, subprocess, sys, tempfile
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from score_card import PRODUCT  # noqa: E402  (Vault Architect, or Vault Auditor in the free copy)

EVERY = ("daily", "weekly", "monthly")
AT = "12:00"  # a missed run starts as soon as the PC is on again (StartWhenAvailable)


def scan_folder(vault, args):
    out = next((args[i + 1] for i, a in enumerate(args[:-1]) if a == "--out"), None)
    return Path(out).resolve() if out else vault.parent / ".vault-architect" / vault.name


def task_name(vault):
    return f"{PRODUCT} audit ({re.sub(r'[\\/:*?\"<>|]', '-', vault.name)})"


def schtasks(*args):
    exe = os.environ.get("VP_SCHTASKS")
    cmd = ([sys.executable, exe] if exe and exe.endswith(".py") else [exe or "schtasks"]) + list(args)
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", timeout=60, stdin=subprocess.DEVNULL)
    except (OSError, subprocess.SubprocessError) as e:
        return False, type(e).__name__
    return r.returncode == 0, (r.stderr or r.stdout).strip()[:300]


def trigger(every, today):
    start = f"<StartBoundary>{today.isoformat()}T{AT}:00</StartBoundary><Enabled>true</Enabled>"
    if every == "daily":
        rule = "<ScheduleByDay><DaysInterval>1</DaysInterval></ScheduleByDay>"
    elif every == "weekly":
        day = today.strftime("%A")
        rule = f"<ScheduleByWeek><WeeksInterval>1</WeeksInterval><DaysOfWeek><{day} /></DaysOfWeek></ScheduleByWeek>"
    else:
        months = "".join(f"<{m} />" for m in ("January", "February", "March", "April", "May", "June", "July", "August",
                                              "September", "October", "November", "December"))
        rule = f"<ScheduleByMonth><DaysOfMonth><Day>{min(today.day, 28)}</Day></DaysOfMonth><Months>{months}</Months></ScheduleByMonth>"
    return f"<CalendarTrigger>{start}{rule}</CalendarTrigger>"


def task_xml(vault, every, today):
    exe = Path(sys.executable)
    quiet = exe.with_name("pythonw.exe")  # no console window; without it, conhost --headless hides one
    args = f'"{HERE / "audit_schedule.py"}" run "{vault}"'
    if quiet.is_file():
        command = quiet
    else:
        command = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32" / "conhost.exe"
        args = f'--headless "{exe}" {args}'
    return f"""<?xml version="1.0" encoding="UTF-16"?>
<Task version="1.2" xmlns="http://schemas.microsoft.com/windows/2004/02/mit/task">
  <RegistrationInfo><Description>Audits your vault {escape(every)} and keeps the result in your audit log. Changes no note. Made by {escape(PRODUCT)}.</Description></RegistrationInfo>
  <Triggers>{trigger(every, today)}</Triggers>
  <Principals><Principal id="Author"><LogonType>InteractiveToken</LogonType><RunLevel>LeastPrivilege</RunLevel></Principal></Principals>
  <Settings>
    <MultipleInstancesPolicy>IgnoreNew</MultipleInstancesPolicy>
    <DisallowStartIfOnBatteries>false</DisallowStartIfOnBatteries>
    <StopIfGoingOnBatteries>false</StopIfGoingOnBatteries>
    <StartWhenAvailable>true</StartWhenAvailable>
    <ExecutionTimeLimit>PT1H</ExecutionTimeLimit>
    <Hidden>true</Hidden>
  </Settings>
  <Actions Context="Author"><Exec><Command>{escape(str(command))}</Command><Arguments>{escape(args)}</Arguments></Exec></Actions>
</Task>
"""


def turn_on(vault, every, scan_args, today=None):
    home = scan_folder(vault, [])  # schedule.json always sits here, so off, status and run find it
    home.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as d:
        x = Path(d) / "task.xml"
        x.write_text(task_xml(vault, every, today or dt.date.today()), encoding="utf-16")
        ok, err = schtasks("/Create", "/TN", task_name(vault), "/XML", str(x), "/F")
    if not ok:
        return f"REFUSED: the scheduled audit could not be added ({err or 'schtasks failed'}). Nothing changed."
    (home / "schedule.json").write_text(json.dumps({"every": every, "scan_args": scan_args}, indent=1), encoding="utf-8")
    return f"Scheduled audit: on, {every}, at {AT} (or as soon as the PC is on). Turn it off: audit_schedule.py off \"{vault}\""


def turn_off(vault):
    ok, err = schtasks("/Delete", "/TN", task_name(vault), "/F")
    if not ok and "cannot find" not in err.lower():
        return f"REFUSED: the scheduled audit could not be removed ({err or 'schtasks failed'})."
    home = scan_folder(vault, [])  # "off" is kept, so the question is never asked again
    home.mkdir(parents=True, exist_ok=True)
    f = home / "schedule.json"
    old = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    f.write_text(json.dumps({"every": "off", "scan_args": old.get("scan_args", [])}, indent=1), encoding="utf-8")
    return "Scheduled audit: off."


def status(vault):
    f = scan_folder(vault, []) / "schedule.json"
    if not f.is_file():
        return "Scheduled audit: not set up yet."
    ok, _ = schtasks("/Query", "/TN", task_name(vault))
    every = json.loads(f.read_text(encoding="utf-8"))["every"]
    return f"Scheduled audit: on, {every}." if ok and every != "off" else "Scheduled audit: off."


def run(vault):
    """What the task runs: the scan with the stored flags, then the score card. A failure goes to schedule.log."""
    f = scan_folder(vault, []) / "schedule.json"
    scan_args = json.loads(f.read_text(encoding="utf-8"))["scan_args"] if f.is_file() else []
    out = scan_folder(vault, scan_args)
    out.mkdir(parents=True, exist_ok=True)
    steps = [[sys.executable, str(HERE / "vault_scan.py"), str(vault), *scan_args, "--html"],
             [sys.executable, str(HERE / "score_card.py"), str(out), "--html"]]
    for cmd in steps:
        r = subprocess.run(cmd, capture_output=True, text=True, errors="replace", stdin=subprocess.DEVNULL)
        if r.returncode:
            with open(out / "schedule.log", "a", encoding="utf-8") as log:
                log.write(f"{dt.datetime.now():%Y-%m-%d %H:%M} {Path(cmd[1]).name} exit {r.returncode}: {r.stderr.strip()[-500:]}\n")
            return r.returncode
    return 0


def main(argv):
    if len(argv) < 2 or argv[0] not in ("on", "off", "status", "run"):
        print(__doc__)
        return 2
    cmd, vault, rest = argv[0], Path(argv[1]).resolve(), argv[2:]
    scan_args = rest[rest.index("--") + 1:] if "--" in rest else []
    head = rest[:rest.index("--")] if "--" in rest else rest
    every = head[head.index("--every") + 1] if "--every" in head and head.index("--every") + 1 < len(head) else "weekly"
    if every not in EVERY:
        print(f"REFUSED: --every must be one of {', '.join(EVERY)}.")
        return 2
    if cmd == "run":
        return run(vault)
    if not vault.is_dir():
        print(f"REFUSED: no folder at {vault}.")
        return 2
    stored = scan_folder(vault, []) / "schedule.json"
    if cmd == "on" and "--" not in rest and stored.is_file():  # a change of interval keeps the flags the setup gave
        scan_args = json.loads(stored.read_text(encoding="utf-8"))["scan_args"]
    msg = turn_on(vault, every, scan_args) if cmd == "on" else turn_off(vault) if cmd == "off" else status(vault)
    print(msg)
    return 1 if msg.startswith("REFUSED") else 0


if __name__ == "__main__":
    import no_window  # noqa: F401  (the task runs windowless: children get no console window)
    sys.exit(main(sys.argv[1:]))
