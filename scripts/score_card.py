"""Score card from the saved scans: score over time, a share badge, the three biggest wins. Reads only; nothing leaves the PC.

Usage: python score_card.py <scan folder or scan-*.json> [--json]
A folder: its newest scan. A scan file: that scan, compared with the one saved before it in the same folder.
--json prints the same card as data, for a report or card to restyle."""
import argparse, json, sys
from pathlib import Path

PRODUCT_URL = "https://vaultplaza.com/product.html"
# Each part's share of Vault Health, from vault_scan.py's score formula (health = 0.35 cleanliness + 0.30 tokens + 0.35 structure).
# tests/test_score_card.py checks these give back the scanner's health score, so a scanner change can't leave them behind.
WEIGHTS = {"links_ok": .35 * .45, "junk_ok": .35 * .25, "orphan_ok": .35 * .30,
           "size_ok": .30 * .5, "boot_ok": .30 * .3, "stub_ok": .30 * .2,
           "moc_coverage": .35 * .30, "reach_3_hops": .35 * .35, "depth_ok": .35 * .15,
           "frontmatter_coverage": .35 * .10, "dup_ok": .35 * .10}
WHAT = {"links_ok": "Repair the broken links", "junk_ok": "Clear out the empty notes, files and folders",
        "orphan_ok": "Connect the notes nothing links to", "size_ok": "Split the oversized notes",
        "boot_ok": "Shrink what your agent reads at every start", "stub_ok": "Fill out or merge the stub notes",
        "moc_coverage": "Give every folder an index note", "reach_3_hops": "Make every note reachable from your entry note",
        "depth_ok": "Flatten the deepest folders", "frontmatter_coverage": "Add properties to the notes without them",
        "dup_ok": "Give notes that share a name their own names"}
NAMES = {"health": "Vault Health", "token_efficiency": "Token Efficiency", "cleanliness": "Cleanliness",
         "structure": "Structure & Navigation"}


def parts_of(d):
    """The parts as the score counts them: with no entry note, reachability counts as 0."""
    p = dict(d["score_parts"])
    if not d.get("entries"):
        p["reach_3_hops"] = 0.0
    return p


def health_of(d):
    return 100 * sum(WEIGHTS[k] * v for k, v in parts_of(d).items())


def wins(d, n=3):
    """The n parts that would lift Vault Health most if fixed, each with the score it alone would reach."""
    now, p = d["scores"]["health"], parts_of(d)
    gain = {k: 100 * WEIGHTS[k] * (1 - v) for k, v in p.items()}
    top = sorted((k for k in gain if gain[k] >= 0.5), key=lambda k: -gain[k])[:n]
    what = lambda k: "Add an entry note your agent starts from" if k == "reach_3_hops" and not d.get("entries") else WHAT[k]
    return [{"what": what(k), "reach": round(min(100.0, now + gain[k]), 1)} for k in top]


def badge(d):
    """One Markdown line for a README or a post: the score, its grade, a link to the product page. No name or path."""
    return f"[Vault Health {round(d['scores']['health'])}/100 ({d['grades']['health']}) · checked with Vault Auditor]({PRODUCT_URL})"


def counts(d):
    return {k: len(v) for k, v in d["issues"].items()}


def card(scan):
    scans = sorted(scan.parent.glob("scan-*.json"))
    scans = scans[:scans.index(scan) + 1] if scan in scans else [scan]
    data = [json.loads(p.read_text(encoding="utf-8")) for p in scans]
    d, old = data[-1], (data[-2] if len(data) > 1 else None)
    history = [{"scanned": x["scanned"], "health": x["scores"]["health"], "same_formula": x.get("scorer") == d.get("scorer")}
               for x in data[-6:]]
    findings = {}
    if old:
        a, b = counts(old), counts(d)
        findings = {k: [a.get(k, 0), b.get(k, 0)] for k in sorted(set(a) | set(b)) if a.get(k, 0) or b.get(k, 0)}
    return {"scan": str(scan), "scores": d["scores"], "previous": old["scores"] if old else None, "history": history,
            "findings": findings, "badge": badge(d), "wins": wins(d)}


def render(c):
    L = ["## Score over time"]
    if c["previous"]:
        L += [f"- {NAMES[k]}: {c['previous'][k]} -> {v}" for k, v in c["scores"].items()]
        if len(c["history"]) > 2:
            L.append("- Vault Health by scan: " + ", ".join(f"{h['health']} ({h['scanned'][:10]})" for h in c["history"]))
        if not all(h["same_formula"] for h in c["history"]):
            L.append("- (an older scan used an older formula: its scores are approximate)")
        L += ["", "Findings, previous scan -> now:"] + [f"- {k}: {a} -> {b}" for k, (a, b) in c["findings"].items()]
    else:
        L.append("- This is the first scan: rerun after a cleanup to see old to new.")
    L += ["", "## Share", c["badge"], "", "## Three biggest wins"]
    L += [f"{i}. {w['what']}: Vault Health {w['reach']}" for i, w in enumerate(c["wins"], 1)] or ["- Nothing left to win."]
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scan")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    p = Path(a.scan).resolve()
    if p.is_dir():
        p = max(p.glob("scan-*.json"), default=None)
    if not p or not p.is_file():
        print(f"REFUSED: no scan found at {a.scan}. Run vault_scan.py first.")
        return 1
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except AttributeError:
        pass
    c = card(p)
    print(json.dumps(c, indent=1, ensure_ascii=False) if a.json else render(c))
    return 0


if __name__ == "__main__":
    sys.exit(main())
