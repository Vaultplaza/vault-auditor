"""score_card.py: score over time, the share badge, the three biggest wins. Run: python tests/test_score_card.py (prints N/M passed)."""
import json, os, subprocess, sys, tempfile, time
from pathlib import Path

S = Path(__file__).resolve().parent.parent / "scripts"
sys.path.insert(0, str(S))
res = []


def check(name, cond):
    res.append(bool(cond))
    print(("ok    " if cond else "FAIL  ") + name)


def run(*a):
    r = subprocess.run([sys.executable, *map(str, a)], capture_output=True, text=True, encoding="utf-8",
                       env=dict(os.environ, VAULT_AUDITOR_EVENTS="off"))
    return r.returncode, r.stdout + r.stderr


with tempfile.TemporaryDirectory() as tmp:
    V, out = Path(tmp) / "My vault", Path(tmp) / "out"
    for rel, text in {"Home.md": "# Home\n[[Projects]] [[Ghost]]\n", "Projects/Projects.md": "# Projects\n[[A]] [[B]] [[Gone]]\n",
                      "Projects/A.md": "---\ntags: [x]\n---\n" + "word " * 300, "Projects/B.md": "short",
                      "Projects/Empty.md": "", "Lonely.md": "nobody links here " * 20}.items():
        (V / rel).parent.mkdir(parents=True, exist_ok=True)
        (V / rel).write_text(text, encoding="utf-8")
    code, txt = run(S / "vault_scan.py", V, "--out", out)
    check("the scanner runs on the test vault", code == 0)
    first = sorted(out.glob("scan-*.json"))[-1]

    try:
        import score_card
    except ImportError as e:
        print("FAIL  score_card.py imports:", e)
        print(f"{sum(res)}/{len(res) + 1} passed")
        sys.exit(1)

    # the wins rest on the scanner's formula: the weights must give back its health score, or a scanner change broke them
    d = json.loads(first.read_text(encoding="utf-8"))
    check("the weights give back the scanner's health score", abs(score_card.health_of(d) - d["scores"]["health"]) < 0.2)
    check("every part has a weight and a label", set(d["score_parts"]) == set(score_card.WEIGHTS) == set(score_card.WHAT))

    wins = score_card.wins(d)
    check("three wins", len(wins) == 3)
    check("biggest first, each reaches above today", [w["reach"] for w in wins] == sorted((w["reach"] for w in wins), reverse=True)
          and all(w["reach"] > d["scores"]["health"] for w in wins))
    check("a win says what, never a path or note name", all("/" not in w["what"] and "Projects" not in w["what"] for w in wins))
    perfect = dict(d, score_parts={k: 1.0 for k in d["score_parts"]}, entries=["Home.md"], scores=dict(d["scores"], health=100.0))
    check("nothing to win on a perfect vault", score_card.wins(perfect) == [])

    b = score_card.badge(d)
    check("badge is one line", "\n" not in b)
    check("badge names the health score and grade", f"{round(d['scores']['health'])}/100" in b and f"({d['grades']['health']})" in b)
    check("badge links the product page", "(https://vaultplaza.com/product.html" in b)
    check("badge holds no vault name or path", "My vault" not in b and tmp not in b and "\\" not in b)

    # a second scan after a fix: the rerun shows old to new per score and per finding
    (V / "Projects/Empty.md").unlink()
    (V / "Projects/Projects.md").write_text("# Projects\n[[A]] [[B]]\n", encoding="utf-8")
    time.sleep(1.1)  # the scanner names a scan to the second
    run(S / "vault_scan.py", V, "--out", out)
    scans = sorted(out.glob("scan-*.json"))
    check("two saved scans", len(scans) == 2)
    code, txt = run(S / "score_card.py", out)
    print(txt)
    check("score_card.py runs on the scan folder", code == 0)
    new = json.loads(scans[-1].read_text(encoding="utf-8"))
    check("score over time: health old to new",
          f"{d['scores']['health']} -> {new['scores']['health']}" in txt)
    check("per finding: broken links old to new", f"broken_links: {len(d['issues']['broken_links'])} -> {len(new['issues']['broken_links'])}" in txt)
    check("per finding: empty notes old to new", "empty_notes: 1 -> 0" in txt)
    check("a finding at 0 both times stays out", "control_chars:" not in txt)
    check("the badge and the wins are printed", "## Share" in txt and "## Three biggest wins" in txt)
    code, js = run(S / "score_card.py", scans[-1], "--json")
    card = json.loads(js)
    check("--json gives the same card to restyle", set(card) >= {"history", "findings", "badge", "wins"}
          and card["history"][-1]["health"] == new["scores"]["health"])
    code, one = run(S / "score_card.py", scans[0])
    check("a first scan has no history yet, says so", code == 0 and "first scan" in one)
    code, none = run(S / "score_card.py", Path(tmp) / "nothing")
    check("no scan: a plain refusal, exit 1", code == 1 and "no scan" in none.lower())

print(f"{sum(res)}/{len(res)} passed")
sys.exit(0 if all(res) else 1)
