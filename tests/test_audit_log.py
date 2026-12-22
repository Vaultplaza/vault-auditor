"""Audit log, "Since last time" and the HTML report with share cards. Run: python tests/test_audit_log.py (prints N/M passed)."""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path

S = Path(__file__).resolve().parent.parent / "scripts"
res = []
SECRET = "zebra-quartz-7731"  # note text that must never reach the log or a card


def check(name, cond):
    res.append(bool(cond))
    print(("ok    " if cond else "FAIL  ") + name)


def run(*a):
    r = subprocess.run([sys.executable, *map(str, a)], capture_output=True, text=True, encoding="utf-8",
                       env=dict(os.environ, VAULT_AUDITOR_EVENTS="off"))
    return r.returncode, r.stdout + r.stderr


def log_lines(out):
    p = out / "audits.jsonl"
    return [json.loads(x) for x in p.read_text(encoding="utf-8").splitlines() if x.strip()] if p.exists() else []


with tempfile.TemporaryDirectory() as tmp:
    V, out = Path(tmp) / "Kestrel notes", Path(tmp) / "out"
    notes = {"Home.md": "# Home\n[[Projects]] [[Solutions]] [[Ghost]]\n",
             "Projects/Projects.md": "# Projects\n[[A]] [[B]] [[Old]] [[Gone]]\n",
             "Projects/A.md": "---\ntags: [x]\n---\n" + f"{SECRET} " + "word " * 300,
             "Projects/B.md": "---\ntags: [x]\n---\n" + "word " * 60, "Projects/Old.md": "word " * 60,
             "Projects/Empty.md": "", "Solutions.md": "# Solutions\n" + "fix " * 80, "Lonely.md": "nobody links here " * 20}
    two_days = time.time() - 2 * 86400
    for rel, text in notes.items():
        (V / rel).parent.mkdir(parents=True, exist_ok=True)
        (V / rel).write_text(text, encoding="utf-8")
        os.utime(V / rel, (two_days, two_days))
    old = time.time() - 40 * 86400
    os.utime(V / "Projects/Old.md", (old, old))

    run(S / "vault_scan.py", V, "--out", out)
    code, first = run(S / "score_card.py", out, "--html")
    check("score_card.py --html runs on a first audit", code == 0)
    lines = log_lines(out)
    check("the first audit is logged: one line in audits.jsonl", len(lines) == 1)
    rec = lines[0] if lines else {}
    check("a record holds time, scores, parts, findings, notes, links, stale, changed, wins",
          set(rec) >= {"time", "scan", "scores", "parts", "findings", "notes", "links", "stale", "changed", "wins"})
    check("findings are counts only", all(isinstance(v, int) for v in rec.get("findings", {}).values()) and rec.get("findings"))
    raw = (out / "audits.jsonl").read_text(encoding="utf-8") if (out / "audits.jsonl").exists() else ""
    check("no note text in the log", SECRET not in raw and "word word" not in raw)
    check("no vault path in the log", tmp not in raw and tmp.replace("\\", "\\\\") not in raw)
    check("stale: the note untouched for 40 days counts (30-day line)", rec.get("stale") == 1)
    check("the first audit says so", "First audit: run it again later to see what changed" in first)
    rep = out / "audit-report.html"
    check("the report and both share cards are written",
          rep.exists() and (out / "share-card-story.html").exists() and (out / "share-card-wide.html").exists())
    h1 = rep.read_text(encoding="utf-8") if rep.exists() else ""
    check("the report shows the first-audit line", "First audit: run it again later to see what changed" in h1)
    check("the report shows the health score", f">{round(json.loads(sorted(out.glob('scan-*.json'))[-1].read_text(encoding='utf-8'))['scores']['health'])}<" in h1)
    code, _ = run(S / "score_card.py", out)
    check("carding the same scan again logs nothing new", len(log_lines(out)) == 1)

    # second audit: fix a broken link and the empty note, add a note, remove one, edit three
    time.sleep(1.2)
    (V / "Projects/Projects.md").write_text("# Projects\n[[A]] [[B]] [[Old]] [[New]]\n", encoding="utf-8")
    (V / "Projects/Empty.md").unlink()
    (V / "Lonely.md").unlink()
    (V / "Projects/New.md").write_text("# New\n" + "word " * 60, encoding="utf-8")
    (V / "Home.md").write_text("# Home\n[[Projects]] [[Solutions]]\n", encoding="utf-8")
    (V / "Solutions.md").write_text("# Solutions\n" + "fix " * 90, encoding="utf-8")
    (V / "Projects/A.md").write_text("---\ntags: [x]\n---\n" + f"{SECRET} " + "word " * 310, encoding="utf-8")
    run(S / "vault_scan.py", V, "--out", out)
    code, second = run(S / "score_card.py", out, "--html")
    print(second)
    lines = log_lines(out)
    check("the second audit adds one line", len(lines) == 2)
    r2 = lines[-1] if len(lines) == 2 else {}
    check("Since last time is printed", "Since last time" in second)
    check("it names the broken links that went", "Broken links" in second and "fewer" in second)
    check("it counts the notes added and removed", "1 note added" in second and "2 notes removed" in second)
    check("it says the health score moved", "Vault Health up" in second)
    ch = r2.get("changed", [])
    check("changed notes are logged by name", "A" in ch and "Solutions" in ch and "New" in ch)
    check("the entry note and folder indexes stay out of the favourites", "Home" not in ch and "Projects" not in ch)
    check("a record keeps how many of last audit's wins were done", r2.get("fixes_done", 0) >= 1)
    check("the streak is shown", "streak" in second.lower())
    h2 = rep.read_text(encoding="utf-8") if rep.exists() else ""
    check("the report has Since last time, favourite notes and links over time",
          "Since last time" in h2 and "Favorite notes" in h2 and "Your favorite" not in h2 and "Links over time" in h2)
    cards = "".join(p.read_text(encoding="utf-8") for p in out.glob("share-card-*.html"))
    check("no vault name, path or note text on the share cards", "Kestrel" not in cards and tmp not in cards and SECRET not in cards)
    # a card is a fixed canvas (1080 or 1200 px): opened in a phone window it must shrink to fit, never cut off
    for p in out.glob("share-card-*.html"):
        t = p.read_text(encoding="utf-8")
        w = "1080" if "story" in p.name else "1200"
        check(f"{p.name} scales down to a narrower window", f"innerWidth/{w}" in t and "zoom" in t)

    # the last line speaks to this vault, from this audit and the ones before
    check("the report's last line is about this vault, not the generic one",
          "works on the vault you already have" not in h2 and "Get Vault Architect" in h2 and "Vault Architect" in h2.split('class="card cta"')[-1])
    check("the printed card ends with the next step", "## Next step" in second)

    # score over time reads the log, not the saved scans
    for p in sorted(out.glob("scan-*.json"))[:-1]:
        p.unlink()
    code, js = run(S / "score_card.py", out, "--json")
    check("history comes from the log after the old scan is gone", code == 0 and len(json.loads(js)["history"]) == 2)

print(f"{sum(res)}/{len(res)} passed")
sys.exit(0 if all(res) else 1)
