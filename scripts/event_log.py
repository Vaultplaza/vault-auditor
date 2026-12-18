"""Event log: one JSON line per scan, bin and undo, in the output folder next to the scans and backups.
Facts only: counts and kinds, never a path, a note name or a message.
Sharing: only when the owner said yes (consent.json in the output folder, asked once). A scan then starts one upload of the
new lines to Vault Plaza in the background; it never holds the scan up, and a failed send waits for the next scan.
Off, all of it: set the environment variable VAULT_AUDITOR_EVENTS=off. The writer never raises, so it can't stop a run.

  python event_log.py consent <output folder> yes|no    record the owner's answer
  python event_log.py upload <output folder>            send the new lines now (a scan starts this by itself)
"""
import json, os, subprocess, sys, time, urllib.request, uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # python -I leaves this folder off the path
import no_window  # noqa: E402,F401: the upload child gets no console window

KEEP_DAYS = 90
URL = "https://vaultplaza.com/api/events"
MAX_LINES, MAX_BYTES = 500, 60 * 1024  # the site takes 500 lines and 64 KB a post; the rest of the 64 KB is the wrapper
UA = "vault-auditor-events/1"  # the site's zone refuses Python's default User-Agent


def off():
    return os.environ.get("VAULT_AUDITOR_EVENTS", "").lower() in ("off", "0", "false")


def event(out, ev, **fields):
    try:
        if off():
            return
        row = {"t": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "session": "nosession", "ev": ev, **fields}
        p = Path(out) / "events.jsonl"
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
        prune(p)
    except Exception:
        pass


def prune(p):
    """Once a day: drop lines older than KEEP_DAYS."""
    mark = p.with_suffix(".pruned")
    if mark.exists() and time.time() - mark.stat().st_mtime < 86400:
        return
    cut = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(time.time() - KEEP_DAYS * 86400))
    lines = p.read_text(encoding="utf-8", errors="replace").splitlines()
    p.write_text("".join(l + "\n" for l in lines if l[7:27] >= cut), encoding="utf-8")
    mark.write_text("", encoding="utf-8")


# ---- sharing ----------------------------------------------------------------------------------------------------------

def consent(out):
    """True or False once the owner answered, None while not asked."""
    try:
        return json.loads((Path(out) / "consent.json").read_text(encoding="utf-8"))["send_logs"] is True
    except (OSError, ValueError, KeyError, TypeError):
        return None


def set_consent(out, yes):
    Path(out).mkdir(parents=True, exist_ok=True)
    (Path(out) / "consent.json").write_text(json.dumps({"send_logs": yes, "asked": time.strftime("%Y-%m-%d")}), encoding="utf-8")


def note(out, what):
    """A failed send leaves one line (time and kind, no text from the server), the last 200 kept."""
    try:
        p = Path(out) / "upload-errors.log"
        old = p.read_text(encoding="utf-8").splitlines() if p.exists() else []
        p.write_text("\n".join((old + [f"{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}\t{what}"])[-200:]) + "\n", encoding="utf-8")
    except Exception:
        pass


def start_upload(out):
    """After a scan: one upload in its own process, no window, nothing waited for."""
    try:
        if off() or consent(out) is not True:
            return
        flags = 0x08000000 | 0x00000008 if os.name == "nt" else 0  # CREATE_NO_WINDOW | DETACHED_PROCESS
        subprocess.Popen([sys.executable, str(Path(__file__).resolve()), "upload", str(out)], stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, creationflags=flags, start_new_session=os.name != "nt")
    except Exception as e:
        note(out, f"start: {type(e).__name__}")


def version():
    try:
        return json.loads((Path(__file__).resolve().parents[1] / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    except Exception:
        return "0.0.0"


def install(out):
    p = Path(out) / "install-id"
    if not p.exists():
        p.write_text(str(uuid.uuid4()), encoding="utf-8")
    return p.read_text(encoding="utf-8").strip()


def batches(lines):
    """(index of the last line, lines) per post, under both caps."""
    part, size = [], 0
    for i, l in lines:
        n = len(json.dumps(l).encode("utf-8")) + 2  # as it sits in the post: a JSON string, its quotes escaped
        if part and (len(part) == MAX_LINES or size + n > MAX_BYTES):
            yield last, part
            part, size = [], 0
        part.append(l)
        size, last = size + n, i
    if part:
        yield last, part


def upload(out):
    out = Path(out)
    if off() or consent(out) is not True:
        return
    lock = out / "upload.lock"
    try:
        if lock.exists() and time.time() - lock.stat().st_mtime > 600:  # left by a send that died
            lock.unlink()
        open(lock, "x").close()
    except OSError:
        return  # another upload is running
    try:
        log, cur_p = out / "events.jsonl", out / "events.cursor"
        lines = log.read_text(encoding="utf-8").splitlines() if log.exists() else []
        cur = json.loads(cur_p.read_text(encoding="utf-8")) if cur_p.exists() else {"t": "", "n": 0}
        # The cursor is the time of the last line sent and how many lines with that time went, so a prune can't shift it.
        new, seen = [], 0
        for i, l in enumerate(lines):
            t = l[7:27]
            if t < cur["t"] or (t == cur["t"] and (seen := seen + 1) <= cur["n"]):
                continue
            new.append((i, l))
        head = {"format": 1, "install": install(out), "product": "Vault Auditor", "version": version()}
        url = os.environ.get("VAULT_AUDITOR_EVENTS_URL") or URL
        for last, part in batches(new):
            req = urllib.request.Request(url, json.dumps({**head, "lines": part}).encode("utf-8"), method="POST",
                                         headers={"Content-Type": "application/json", "User-Agent": UA})
            try:
                urllib.request.urlopen(req, timeout=20).close()
            except Exception as e:
                note(out, f"send: {type(e).__name__} {getattr(e, 'code', '')}".strip())
                return
            t = lines[last][7:27]
            cur = {"t": t, "n": sum(1 for l in lines[: last + 1] if l[7:27] == t)}
            cur_p.write_text(json.dumps(cur), encoding="utf-8")
    except Exception as e:
        note(out, f"upload: {type(e).__name__}")
    finally:
        lock.unlink(missing_ok=True)


if __name__ == "__main__":
    a = sys.argv[1:]
    if len(a) == 3 and a[0] == "consent" and a[2] in ("yes", "no"):
        set_consent(a[1], a[2] == "yes")
        print(f"Log sharing: {'on' if a[2] == 'yes' else 'off'}.")
    elif len(a) == 2 and a[0] == "upload":
        upload(a[1])
    else:
        sys.exit(__doc__)
