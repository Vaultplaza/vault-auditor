# Generated from Vault Architect: the next release overwrites changes made here.
"""Score card from the saved scans: score over time, what changed since last time, a share badge, the three biggest wins.
Every audit adds one line to audits.jsonl in the scan folder: time, scores, finding counts and the names of changed notes,
never note text. Nothing leaves the PC.

Usage: python score_card.py <scan folder or scan-*.json> [--json] [--html]
A folder: its newest scan. A scan file: that scan, compared with the audit logged before it.
--json prints the card as data; --html also writes audit-report.html and two share cards next to the scans."""
import argparse, datetime as dt, json, re, sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))  # python -I leaves this folder off the path
from vault_scan import SKIP_DIRS, DAILY, TEMPLATE  # noqa: E402: the scanner's own rules for what a live note is
from vault_apply import ARCHIVE  # noqa: E402
try:
    import next_step  # noqa: E402: the free auditor's last line and suggestions; not in Vault Architect
except ImportError:
    next_step = None

PRODUCT = "Vault Auditor"
PRODUCT_URL = "https://vaultplaza.com/product.html"
LOG = "audits.jsonl"
STALE_DAYS = 30
KB = re.compile(r"solution|knowledge", re.I)  # Knowledge Base notes stay in the favourites even when they are an index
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
# finding kinds as the report names them: label -> the scanner's issue keys it sums
KINDS = {"Broken links": ["broken_links", "broken_heading_links"],
         "Notes nothing links to": ["orphans_isolated", "orphans_unlinked"],
         "Empty notes, files and folders": ["empty_notes", "empty_files", "empty_folders"],
         "Notes out of reach from your entry note": ["unreachable_from_entry_3_hops"],
         "Folders without an index note": ["folders_without_index"], "Oversized notes": ["monoliths"],
         "Notes that share a name": ["duplicate_names"], "Stub notes": ["stubs"], "Untitled notes": ["untitled"],
         "Notes with hidden control characters": ["control_chars"], "Notes only daily notes link to": ["only_linked_from_daily"],
         "Script paths that no longer exist": ["missing_script_paths"], "Attachments no note uses": ["unused_attachments"],
         "Notes with only properties": ["property_only"], "Broken links in your archive": ["broken_in_archive"]}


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
    return [{"key": k, "what": what(k), "reach": round(min(100.0, now + gain[k]), 1)} for k in top]


def badge(d):
    """One Markdown line for a README or a post: the score, its grade, a link to the product page. No name or path."""
    return f"[Vault Health {round(d['scores']['health'])}/100 ({d['grades']['health']}) · checked with {PRODUCT}]({PRODUCT_URL})"


def counts(d):
    return {k: len(v) for k, v in d["issues"].items()}


def kind_counts(findings):
    return {label: sum(findings.get(k, 0) for k in keys) for label, keys in KINDS.items()}


# ---- the audit log ----------------------------------------------------------------------------------------------
def read_log(out):
    p = out / LOG
    if not p.exists():
        return []
    rows = []
    for line in p.read_text(encoding="utf-8").splitlines():
        try:
            rows.append(json.loads(line))
        except ValueError:
            continue  # a torn line from a crash costs that one audit, not the log
    return sorted(rows, key=lambda r: r["scan"])  # scan-<stamp>.json: unique and in order, unlike two scans in one second


def note_stats(d, since):
    """Stale count, changed note names and notes created, read from the vault's own file dates. None when the vault is gone."""
    V = Path(d["vault"])
    if not V.is_dir():
        return None, [], None
    now = dt.datetime.fromisoformat(d["scanned"]).timestamp()
    key = set(d.get("entries", [])) | {f["index"] for f in d.get("folders", []) if f.get("index")}
    stale, changed, added = 0, [], 0
    for root, ds, fs in V.walk():
        ds[:] = [x for x in ds if x not in SKIP_DIRS]
        for f in fs:
            if not f.lower().endswith(".md"):
                continue
            p = root / f
            st = p.stat()
            if since is not None and (getattr(st, "st_birthtime", None) or 0) > since:
                added += 1
            rel = p.relative_to(V)
            if DAILY.fullmatch(p.stem) or any(ARCHIVE.match(x) for x in rel.parts[:-1]) or any(TEMPLATE.search(x) for x in rel.parts):
                continue
            if now - st.st_mtime >= STALE_DAYS * 86400:
                stale += 1
            # ponytail: one-second grain (scan times are whole seconds), so an edit in the scan's own second waits for the next audit
            if since is not None and st.st_mtime > since and (rel.as_posix() not in key or KB.search(p.stem)):
                changed.append(p.stem)
    has_birth = hasattr(V.stat(), "st_birthtime")
    return stale, sorted(changed), (added if since is not None and has_birth else None)


def record(scan, d, prev, live=True):
    """One log line: counts and names the report shows, never note text. live=False backfills a scan the log missed."""
    since = dt.datetime.fromisoformat(prev["time"]).timestamp() + 1 if prev else None
    stale, changed, added = note_stats(d, since) if live else (None, [], None)
    w = [x["key"] for x in wins(d)]
    done = sum(1 for k in (prev or {}).get("wins", []) if d["score_parts"].get(k, 0) > prev["parts"].get(k, 0) + 1e-9) if prev else None
    f = counts(d)
    rec = {"time": d["scanned"], "scan": scan.name, "scores": d["scores"], "parts": d["score_parts"], "findings": f,
           "kinds": kind_counts(f),  # the counts as the report names them (Broken links = note and heading links), one number per thing
           "notes": d["counts"]["notes"], "links": d["counts"]["links"], "stale": stale, "changed": changed,
           "added": added, "wins": w, "fixes_done": done,
           "wiring": sorted(x["check"] for x in d.get("wiring", []) if x["status"] != "ok")}
    return rec


def log_audit(scan, d):
    """Append this audit unless logged; scans the log missed (made before it existed) are backfilled first.
    Returns the log up to and including this audit."""
    out = scan.parent
    log = read_log(out)
    known = {r["scan"] for r in log}
    if scan.name in known:
        return [r for r in log if r["scan"] <= scan.name]
    last = log[-1]["scan"] if log else ""
    if scan.name < last:  # an older scan than the log's newest: compare it, but don't log out of order
        upto = [r for r in log if r["scan"] < scan.name]
        return upto + [record(scan, d, upto[-1] if upto else None, live=False)]
    new = []
    for p in sorted(out.glob("scan-*.json")):
        if p.name in known or p == scan:
            continue
        if last < p.name < scan.name:
            x = json.loads(p.read_text(encoding="utf-8"))
            new.append(record(p, x, (log + new)[-1] if log + new else None, live=False))
    new.append(record(scan, d, (log + new)[-1] if log + new else None))
    with (out / LOG).open("a", encoding="utf-8") as f:
        f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in new)
    return log + new


# ---- the card ---------------------------------------------------------------------------------------------------
def plural(n, one, many=None):
    return f"{n:,} {one if n == 1 else many or one + 's'}"


def since_last(rows):
    """Plain-word lines for what changed between the last two audits."""
    if len(rows) < 2:
        return []
    a, b = rows[-2], rows[-1]
    L = []
    for k, name in NAMES.items():
        x, y = a["scores"][k], b["scores"][k]
        L.append(f"{name} unchanged at {round(y)}" if abs(y - x) < 0.5 else  # a 97.5 to 97.4 wobble is no change
                 f"{name} {'up' if y > x else 'down'} {round(abs(y - x))} ({round(x)} → {round(y)})")
    ka, kb = kind_counts(a["findings"]), kind_counts(b["findings"])
    for label in KINDS:
        x, y = ka[label], kb[label]
        if x != y:
            L.append(f"{label}: {abs(x - y):,} {'fewer' if y < x else 'more'} ({x:,} → {y:,})")
    if b.get("added") is not None:
        removed = b["added"] - (b["notes"] - a["notes"])
        L.append("No notes added or removed" if not b["added"] and not removed
                 else f"{plural(b['added'], 'note')} added, {plural(max(removed, 0), 'note')} removed")
    elif b["notes"] != a["notes"]:
        L.append(f"{plural(abs(b['notes'] - a['notes']), 'note')} {'more' if b['notes'] > a['notes'] else 'fewer'} than last time")
    if a["links"] != b["links"]:
        L.append(f"Links: {a['links']:,} → {b['links']:,}")
    if a.get("stale") is not None and b.get("stale") is not None and a["stale"] != b["stale"]:
        L.append(f"Notes untouched for {STALE_DAYS} days: {a['stale']:,} → {b['stale']:,}")
    if b.get("fixes_done") is not None and a.get("wins"):
        L.append(f"{b['fixes_done']} of last audit's {len(a['wins'])} biggest wins done")
    return L


def streak(rows):
    n = 0
    for r in reversed(rows):
        if not r.get("fixes_done"):
            break
        n += 1
    return n


def favourites(rows, n=5):
    c = Counter(x for r in rows for x in r.get("changed", []))
    return [{"note": k, "audits": v} for k, v in c.most_common(n)]


def card(scan):
    d = json.loads(scan.read_text(encoding="utf-8"))
    rows = log_audit(scan, d)
    old = rows[-2] if len(rows) > 1 else None
    history = [{"scanned": r["time"], "health": r["scores"]["health"]} for r in rows[-12:]]
    findings = {}
    if old:
        a, b = old["findings"], counts(d)
        findings = {k: [a.get(k, 0), b.get(k, 0)] for k in sorted(set(a) | set(b)) if a.get(k, 0) or b.get(k, 0)}
    links = [{"time": r["time"], "broken": kind_counts(r["findings"])["Broken links"],
              "orphans": kind_counts(r["findings"])["Notes nothing links to"]} for r in rows[-12:]]
    return {"scan": str(scan), "scores": d["scores"], "previous": old["scores"] if old else None, "history": history,
            "findings": findings, "since": since_last(rows), "streak": streak(rows), "favourites": favourites(rows),
            "links": links, "audits": len(rows), "stale": rows[-1].get("stale"), "badge": badge(d), "wins": wins(d),
            "trail": [{"kinds": kind_counts(r["findings"]), "parts": r["parts"], "wiring": r.get("wiring", []),
                       "stale": r.get("stale"), "notes": r["notes"]} for r in rows[-5:]]}


FIRST = "First audit: run it again later to see what changed."


def render(c):
    L = ["## Score over time"]
    if c["previous"]:
        L += [f"- {NAMES[k]}: {c['previous'][k]} -> {v}" for k, v in c["scores"].items()]
        if len(c["history"]) > 2:
            L.append("- Vault Health by audit: " + ", ".join(f"{h['health']} ({h['scanned'][:10]})" for h in c["history"]))
        L += ["", "Findings, previous audit -> now:"] + [f"- {k}: {a} -> {b}" for k, (a, b) in c["findings"].items()]
        L += ["", "## Since last time"] + [f"- {x}" for x in c["since"]]
        if c["streak"]:
            L.append(f"- Fix streak: {plural(c['streak'], 'audit')} in a row with a win done")
        if c["favourites"]:
            L.append("- Favorite notes: " + ", ".join(f"{f['note']} ({f['audits']})" for f in c["favourites"]))
    else:
        L.append(f"- {FIRST}")
    if c["stale"] is not None:
        L.append(f"- Notes untouched for {STALE_DAYS} days or more: {c['stale']:,}")
    L += ["", "## Share", c["badge"], "", "## Three biggest wins"]
    L += [f"{i}. {w['what']}: Vault Health {w['reach']}" for i, w in enumerate(c["wins"], 1)] or ["- Nothing left to win."]
    return "\n".join(L)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("scan")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--html", action="store_true", help="also write audit-report.html and two share cards next to the scans")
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
    if next_step and not a.json:
        print(next_step.render(c, json.loads(p.read_text(encoding="utf-8"))))
    if a.html:
        import audit_report
        print(f"\nReport: {audit_report.write(p, c)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
