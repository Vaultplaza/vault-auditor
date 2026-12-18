"""Log sharing: asked once, off unless the owner said yes, one upload of new lines after a scan that never holds the scan up,
a cursor so nothing goes twice, a failed send kept for the next scan. A local server stands in for vaultplaza.com.
Run: python tests/test_upload.py (prints OK)."""
import http.server, json, os, subprocess, sys, tempfile, threading, time, uuid
from pathlib import Path

S = Path(__file__).resolve().parent.parent / "scripts"
bad = 0
got, mode = [], {"status": 200, "delay": 0}


def check(name, cond, info=""):
    global bad
    bad += not cond
    if not cond:
        print("FAIL", name, info)


class Server(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        time.sleep(mode["delay"])
        body = self.rfile.read(int(self.headers["Content-Length"]))
        got.append({"ua": self.headers.get("User-Agent"), "path": self.path, "body": json.loads(body), "size": len(body)})
        self.send_response(mode["status"])
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(b'{"stored": 0, "dropped": 0}')

    def log_message(self, *a):
        pass


srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Server)
threading.Thread(target=srv.serve_forever, daemon=True).start()
ENV = dict(os.environ, VAULT_AUDITOR_EVENTS_URL=f"http://127.0.0.1:{srv.server_port}/api/events")
ENV.pop("VAULT_AUDITOR_EVENTS", None)


def run(*a, env=None):
    t0 = time.monotonic()
    r = subprocess.run([sys.executable, *map(str, a)], capture_output=True, text=True, encoding="utf-8", env=env or ENV)
    check(f"exit 0: {a[0].name} {a[1:2]}", r.returncode == 0, r.stdout + r.stderr)
    return r.stdout + r.stderr, time.monotonic() - t0


def wait(n, secs=20):
    end = time.monotonic() + secs
    while len(got) < n and time.monotonic() < end:
        time.sleep(0.2)
    time.sleep(0.5)  # nothing more should come
    return len(got)


with tempfile.TemporaryDirectory() as tmp:
    T = Path(tmp)
    V, out = T / "vault", T / "out"
    (V / ".obsidian").mkdir(parents=True)
    (V / "Home.md").write_text("[[Note]]\n", encoding="utf-8")
    (V / "Note.md").write_text("words " * 30, encoding="utf-8")
    scan = lambda env=None: run(S / "vault_scan.py", V, "--out", out, env=env)

    text, _ = scan()
    check("not asked yet: the scan says so and names the command", "Log sharing: not asked yet" in text and "event_log.py consent" in text, text[-400:])
    check("not asked yet: nothing sent", wait(1, 3) == 0, got)
    run(S / "event_log.py", "consent", out, "no")
    text, _ = scan()
    check("no: the question is not asked again", "not asked yet" not in text, text[-300:])
    check("no: nothing sent", wait(1, 3) == 0, got)
    check("no: kept in consent.json", json.loads((out / "consent.json").read_text(encoding="utf-8"))["send_logs"] is False)

    run(S / "event_log.py", "consent", out, "yes")
    mode["delay"] = 4  # a slow server must not hold the scan up
    _, took = scan()
    check("yes: the scan does not wait for the upload", took < 3.5, took)
    check("yes: one upload after the scan", wait(1) == 1, got)
    b = got[0]["body"] if got else {}
    check("upload: format, product, version, install", b.get("format") == 1 and b.get("product") == "Vault Auditor"
          and b.get("version") == json.loads((S.parent / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
          and uuid.UUID(b.get("install", "x")).version == 4 and set(b) == {"format", "install", "product", "version", "lines"}, b)
    check("upload: every line so far, as the log's text", [json.loads(l)["ev"] for l in b.get("lines", [])] == ["scan", "scan", "scan"], b.get("lines"))
    check("upload: our own User-Agent, the events path", got and got[0]["ua"].startswith("vault-auditor-events/") and got[0]["path"] == "/api/events", got[:1])
    install = b.get("install")

    mode["delay"] = 0
    scan()
    check("second scan: only the new line goes", wait(2) == 2 and len(got[1]["body"]["lines"]) == 1, [len(g["body"]["lines"]) for g in got])
    check("second scan: same install id", got[-1]["body"]["install"] == install)

    mode["status"] = 500
    scan()
    wait(3)
    errs = out / "upload-errors.log"
    check("a failed send is logged", errs.exists() and "500" in errs.read_text(encoding="utf-8"), errs.read_text(encoding="utf-8") if errs.exists() else "")
    mode["status"] = 200
    scan()
    check("after a failure the backlog goes with the next scan", wait(4) == 4 and len(got[3]["body"]["lines"]) == 2, [len(g["body"]["lines"]) for g in got])

    # a big backlog goes in batches under the site's 64 KB and 500-line caps
    line = (out / "events.jsonl").read_text(encoding="utf-8").splitlines()[-1]
    with open(out / "events.jsonl", "a", encoding="utf-8") as f:
        f.write((line + "\n") * 900)
    n = len(got)
    run(S / "event_log.py", "upload", out)
    sizes = [(len(g["body"]["lines"]), g["size"]) for g in got[n:]]
    check("backlog: batches under 500 lines and 64 KB, all of it", sum(s[0] for s in sizes) == 900 and all(c <= 500 and z <= 64 * 1024 for c, z in sizes) and len(sizes) >= 2, sizes)

    n = len(got)
    scan(env=dict(ENV, VAULT_AUDITOR_EVENTS="off"))
    run(S / "event_log.py", "upload", out, env=dict(ENV, VAULT_AUDITOR_EVENTS="off"))
    check("VAULT_AUDITOR_EVENTS=off: nothing sent even with a yes", wait(n + 1, 3) == n, len(got) - n)

    # the audit log keeps note names, so it never leaves the PC: an upload next to it sends the event lines only
    run(S / "score_card.py", out)
    (out / "audits.jsonl").open("a", encoding="utf-8").write(json.dumps({"changed": ["Zebranote-7Q"]}) + "\n")
    n = len(got)
    run(S / "event_log.py", "upload", out)
    wait(n + 1, 3)
    check("the upload never carries the audit log (no note name from audits.jsonl)", "Zebranote-7Q" not in json.dumps(got[n:]), got[n:])

srv.shutdown()
print("OK" if not bad else f"{bad} FAILED")
sys.exit(1 if bad else 0)
