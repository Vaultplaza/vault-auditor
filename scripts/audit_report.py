# Generated from Vault Architect: the next release overwrites changes made here.
"""The audit report and two share cards as HTML, from score_card.card() and the scan. Local files only.
Writes audit-report.html, share-card-story.html (1080x1920) and share-card-wide.html (1200x630) next to the scans,
plus report-assets/ (stylesheet, Geist font, symbol). The cards hold the scores only: no vault name, path or note name."""
import datetime as dt, html, json, shutil
from pathlib import Path

from score_card import KINDS, FIRST, PRODUCT, STALE_DAYS, kind_counts, next_step, plural

ASSETS = Path(__file__).resolve().parent.parent / "assets" / "report"
esc = html.escape
GRADE_WORDS = {"A": "In great shape", "B": "In good shape", "C": "Needs work", "D": "Needs a cleanup"}
PARTS = [("token_efficiency", "Token Efficiency", "Tokens"), ("cleanliness", "Cleanliness", "Cleanliness"),
         ("structure", "Structure & Navigation", "Structure")]
GOOD = {"cleanliness": "clean", "token_efficiency": "lean", "structure": "easy to find your way around"}
BAD = {"token_efficiency": "Heavy to load.", "cleanliness": "Loose ends to tidy.", "structure": "Hard to find your way around."}
# report groups: what this audit bins after a yes, what Vault Architect fixes, what stays the user's call
BIN = ["Empty notes, files and folders"]
REVIEW = ["Attachments no note uses", "Notes with only properties", "Broken links in your archive"]
CHIP = {"Broken links": "Cleanliness", "Notes nothing links to": "Cleanliness", "Untitled notes": "Cleanliness",
        "Notes with hidden control characters": "Cleanliness", "Oversized notes": "Tokens", "Stub notes": "Tokens",
        "Script paths that no longer exist": "Agent wiring"}


def verdict(s):
    good = [w for k, w in GOOD.items() if s[k] >= 85]
    low = min((k for k in BAD if s[k] < 75), key=lambda k: s[k], default=None)
    head = (", ".join(good[:-1]) + " and " + good[-1] if len(good) > 1 else good[0]).capitalize() + "." if good else ""
    return " ".join(x for x in (head, BAD[low] if low else "") if x) or "Getting there."


def why(d):
    c, i = d["counts"], kind_counts({k: len(v) for k, v in d["issues"].items()})
    return {"token_efficiency": f"{plural(i['Oversized notes'], 'oversized note')}, boot cost ~{c['boot_tokens']:,} tokens a session",
            "cleanliness": f"{plural(i['Broken links'], 'broken link')} of {c['links']:,}, {plural(i['Notes nothing links to'], 'note')} nothing links to",
            "structure": f"{plural(i['Notes out of reach from your entry note'], 'note')} out of reach in 3 steps, "
                         f"{plural(i['Folders without an index note'], 'folder')} without an index"}


def bars(s, cls=""):
    return "".join(f'<div class="{cls or "p"}"><span>{short}</span><b class="num">{round(s[k])}</b>'
                   f'<div class="bar"><i{" class=low" if s[k] < 75 else ""} style="width:{s[k]:.1f}%"></i></div></div>'
                   for k, _, short in PARTS)


def page(title, style, body, fit=None):
    """fit: a card's fixed canvas width; a narrower window (a phone) zooms the whole card down instead of cutting it off."""
    js = (f'<script>const fit=()=>document.documentElement.style.zoom=Math.min(1,innerWidth/{fit});fit();'
          f'addEventListener("resize",fit)</script>') if fit else ""
    return (f'<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">'
            f'<title>{esc(title)}</title><link rel="stylesheet" href="report-assets/look.css"><style>{style}</style></head>'
            f'<body><div class="light"></div><div class="grain"></div>{body}{js}</body></html>')


def next_box(c, d, story):
    if not c["wins"]:
        return ""
    now, to = round(d["scores"]["health"]), round(c["wins"][0]["reach"])
    return (f'<div class="next"><span>One fix away from</span><b class="num">{now} &rarr; <em>{to}</em></b></div>' if story
            else f'<span class="next">One fix away from <b class="num">{to}</b></span>')


def story_card(c, d):
    s, g = d["scores"], d["grades"]["health"]
    return page("Share card", STORY_CSS,
                f'<div class="c"><span class="k">My vault\'s health</span><div class="big num">{round(s["health"])}</div>'
                f'<div class="of">out of 100 <span class="grade">{g}</span></div><h1>{esc(verdict(s))}</h1>'
                f'<div class="parts">{bars(s)}</div>{next_box(c, d, True)}'
                f'<div class="foot"><img src="report-assets/symbol.svg" alt=""><span>{PRODUCT}</span><span>vaultplaza.com</span></div></div>', fit=1080)


def wide_card(c, d):
    s, g = d["scores"], d["grades"]["health"]
    return page("Share card", WIDE_CSS,
                f'<div class="c"><div class="l"><span class="k">My vault\'s health</span><div class="row"><span class="big num">{round(s["health"])}</span>'
                f'<div class="of">/100<span class="grade">{g}</span></div></div><h1>{esc(verdict(s))}</h1>{next_box(c, d, False)}</div>'
                f'<div class="r">{bars(s)}<div class="foot"><img src="report-assets/symbol.svg" alt=""><span>{PRODUCT}</span><span>vaultplaza.com</span></div></div></div>', fit=1200)


def chart(points, h=120):
    """Vault Health over the logged audits: a line with dots, today's value labelled."""
    n = len(points)
    xs = [380.0] if n == 1 else [40 + 340 * i / (n - 1) for i in range(n)]
    ys = [20 + (100 - v) * 0.9 for v in points]
    line = f'<polyline points="{" ".join(f"{x:.0f},{y:.0f}" for x, y in zip(xs, ys))}" fill="none" stroke="#7FDCFF" stroke-width="2"/>' if n > 1 else ""
    dots = "".join(f'<circle cx="{x:.0f}" cy="{y:.0f}" r="{6 if i == n - 1 else 4}" fill="#7FDCFF"/>' for i, (x, y) in enumerate(zip(xs, ys)))
    return (f'<svg viewBox="0 0 400 {h}" width="100%" height="{h}" role="img" aria-label="Vault Health {round(points[-1])} today" class="chart">'
            f'<line x1="0" y1="20" x2="400" y2="20" stroke="rgb(255 255 255 / .06)"/><line x1="0" y1="110" x2="400" y2="110" stroke="rgb(255 255 255 / .06)"/>'
            f'<text x="0" y="14" fill="#8C909C" font-size="11">100</text><text x="0" y="104" fill="#8C909C" font-size="11">0</text>'
            f'{line}{dots}<text x="{xs[-1] + 8:.0f}" y="{ys[-1] + 26:.0f}" text-anchor="end" fill="#EDEEF2" font-size="12">Today {round(points[-1])}</text></svg>')


def findings(d):
    i = kind_counts({k: len(v) for k, v in d["issues"].items()})
    row = lambda label, chip, good=False: (f'<div class="item"><span>{label}</span><span class="n num">{i[label]:,}</span>'
                                           f'<span class="chip{" good" if good else ""}">{chip}</span></div>')
    junk = sum(i[x] for x in BIN)
    out = [f'<div class="grp"><div class="label">This audit can bin now, after your yes</div>'
           + (row(BIN[0], "Nothing to bin", True) if not junk else row(BIN[0], "Cleanliness")) + "</div>"]
    va = sorted((k for k in KINDS if k not in BIN + REVIEW and i[k]), key=lambda k: -i[k])
    if va:
        out.append('<div class="grp"><div class="label">Vault Architect fixes these</div>'
                   + "".join(row(k, CHIP.get(k, "Structure")) for k in va) + "</div>")
    rv = [k for k in REVIEW if i[k]]
    if rv:
        out.append('<div class="grp"><div class="label">For your review</div>' + "".join(row(k, "Your call") for k in rv) + "</div>")
    w = [x["check"] for x in d["wiring"] if x["status"] in ("warn", "fail")]
    out.append(f'<details><summary>Agent wiring</summary><p class="label" style="padding-bottom:16px">'
               f'{"Needs a look: " + esc(", ".join(w)) + "." if w else "Every agent wiring check passed."}</p></details>')
    return "".join(out)


def report(c, d, card_name):
    s, g = d["scores"], d["grades"]["health"]
    when = dt.datetime.fromisoformat(d["scanned"]).strftime("%d-%m-%Y, %H:%M")
    parts = "".join(f'<div class="card part"><span>{name}</span><span class="n num">{round(s[k])}</span>'
                    f'<div class="bar"><i{" class=low" if s[k] < 75 else ""} style="width:{s[k]:.1f}%"></i></div>'
                    f'<span class="why">{esc(why(d)[k])}</span></div>' for k, name, _ in PARTS)
    wins = "".join(f'<div class="card win"><span class="t">{esc(w["what"])}</span><span class="to">'
                   f'{"Vault Health reaches" if n == 0 else "reaches"} <b class="num">{round(w["reach"])}</b></span></div>'
                   for n, w in enumerate(c["wins"])) or '<div class="card win"><span class="t">Nothing left to win.</span></div>'
    first = len(c["history"]) < 2
    time_box = f'<div class="empty"><b>{FIRST}</b></div>' if first else ""
    if first:
        since = f'<p class="soft">{FIRST}</p>'
    else:
        items = c["since"] + ([f"Fix streak: {plural(c['streak'], 'audit')} in a row with a win done"] if c["streak"] else [])
        since = "<ul class=\"since\">" + "".join(f"<li>{esc(x)}</li>" for x in items) + "</ul>"
    extra = ""
    if not first:
        fav = "".join(f'<div class="item"><span>{esc(f["note"])}</span><span class="label num">changed in {plural(f["audits"], "audit")}</span></div>'
                      for f in c["favourites"]) or '<p class="soft">No notes changed since the first audit.</p>'
        lk = "".join(f'<div class="item"><span class="label num">{dt.datetime.fromisoformat(x["time"]).strftime("%d-%m %H:%M")}</span>'
                     f'<span class="num">{x["broken"]:,} broken</span><span class="num soft">{x["orphans"]:,} unlinked</span></div>'
                     for x in c["links"][-6:])
        extra = (f'<section class="duo even"><div class="card pad"><h2>Favorite notes</h2><div class="list">{fav}</div></div>'
                 f'<div class="card pad"><h2>Links over time</h2><div class="list links">{lk}</div></div></section>')
    told = any(x.startswith("Notes untouched") for x in c["since"])  # the change line already says it
    stale = f'<p class="label" style="margin-top:12px">Notes untouched for {STALE_DAYS} days or more: <span class="num">{c["stale"]:,}</span></p>' if c["stale"] is not None and not told else ""
    body = f"""<div class="wrap">
<header><img src="report-assets/symbol.svg" alt=""><b>{PRODUCT}</b><span class="label num">{esc(Path(d["vault"]).name)} &nbsp;{when}</span></header>
<div class="hero"><div class="card score"><div class="row"><span class="label">Vault Health</span><span class="chip ice">{g} &nbsp;{GRADE_WORDS[g]}</span></div>
<div class="big num">{round(s["health"])}<small>/100</small></div><h1>{esc(verdict(s))}</h1></div><div class="parts">{parts}</div></div>
<section><h2>Since last time</h2><div class="card pad">{since}{stale}</div></section>
<section><h2>Three biggest wins</h2><div class="wins">{wins}</div></section>
<section class="duo"><div class="card time"><h2>Score over time</h2>{chart([h["health"] for h in c["history"]])}{time_box}</div>
<div class="card share"><div class="frame"><iframe src="{card_name}" title="Your share card" tabindex="-1"></iframe></div><div><h2>Share your score</h2>
<p>A card with your score and nothing else: no note names, no folders. Nothing leaves your PC unless you post it.</p>
<div class="btns"><a class="btn main" href="{card_name}" target="_blank">Open card</a><button class="btn" id="copy">Copy badge</button></div></div></div></section>
{extra}
<section><h2>What the scan found</h2><div class="card find">{findings(d)}</div></section>
{cta(c, d)}</div>
<script>document.getElementById("copy").onclick=e=>navigator.clipboard.writeText({json.dumps(c["badge"])}).then(()=>e.target.textContent="Copied")</script>"""
    return page("Vault Health Report", REPORT_CSS, body)


def cta(c, d):
    return next_step.cta(c, d) if next_step else ""  # next_step.py ships with the free auditor only


def write(scan, c):
    d = json.loads(Path(scan).read_text(encoding="utf-8"))
    out = Path(scan).parent
    shutil.copytree(ASSETS, out / "report-assets", dirs_exist_ok=True)
    (out / "share-card-story.html").write_text(story_card(c, d), encoding="utf-8")
    (out / "share-card-wide.html").write_text(wide_card(c, d), encoding="utf-8")
    p = out / "audit-report.html"
    p.write_text(report(c, d, "share-card-story.html"), encoding="utf-8")
    return p


REPORT_CSS = """
.wrap{position:relative;z-index:1;max-width:1120px;margin:0 auto;padding:0 32px 80px}
header{display:flex;align-items:center;gap:12px;height:72px}header img{width:28px;height:28px}header b{font-weight:500}header .label{margin-left:auto}
.hero{display:grid;grid-template-columns:1.15fr 1fr;gap:24px;margin-top:24px}
.score{padding:36px 36px 32px}.score .big{font:500 128px/.9 Geist,sans-serif;letter-spacing:-.045em;margin:18px 0 14px}
.score .big small{font-size:30px;color:var(--dim);letter-spacing:-.025em;margin-left:6px}
.score h1{font:500 30px/1.15 Geist,sans-serif;letter-spacing:-.025em}.score .row{display:flex;gap:10px;align-items:center}
.parts{display:grid;gap:12px}.part{padding:20px 22px;display:grid;grid-template-columns:1fr auto;gap:10px 16px;align-items:baseline}
.part .n{font:500 30px/1 Geist,sans-serif;letter-spacing:-.025em}.part .bar,.part .why{grid-column:1/-1}.part .why{color:var(--dim);font-size:12px}
.bar i.low{background:var(--gold)}
h2{font:500 20px/1.2 Geist,sans-serif;letter-spacing:-.015em}section{margin-top:40px}section>h2{margin-bottom:14px}
.pad{padding:24px}.soft{color:var(--soft)}.card.pad>h2{margin-bottom:12px}
.since{list-style:none;columns:2;column-gap:32px}
.since li{color:var(--read);padding-left:14px;position:relative;break-inside:avoid;margin-bottom:8px}.since li:before{content:"";position:absolute;left:0;top:.6em;width:5px;height:5px;border-radius:50%;background:var(--ice)}
.wins{display:grid;grid-template-columns:1.4fr 1fr 1fr;gap:12px}.win{padding:22px;display:flex;flex-direction:column;gap:14px;min-height:150px}
.win:first-child{background:var(--s3)}.win .to{margin-top:auto;display:flex;align-items:baseline;gap:8px;color:var(--dim);font-size:12px}
.win .to b{font:500 20px Geist,sans-serif;color:var(--ice)}.win .t{font:500 16px/1.35 Geist,sans-serif}
.duo{display:grid;grid-template-columns:1fr 1.25fr;gap:24px}.duo.even{grid-template-columns:1fr 1fr}
.time{padding:24px}.chart{margin-top:14px;display:block}
.time .empty{margin-top:18px;padding:22px;border-radius:var(--r-in);background:var(--s1);color:var(--soft)}.time .empty b{color:var(--text);font-weight:500}
.share{padding:24px;display:grid;grid-template-columns:150px 1fr;gap:22px;align-items:center}
.frame{width:150px;height:267px;overflow:hidden;border-radius:var(--r-ctl);box-shadow:var(--drop)}
.frame iframe{width:1080px;height:1920px;border:0;transform:scale(.1389);transform-origin:0 0;pointer-events:none}
.share p{color:var(--soft);margin:6px 0 16px}.btns{display:flex;gap:10px;flex-wrap:wrap}
.list .item,.find .item{display:grid;grid-template-columns:1fr auto auto;gap:16px;align-items:center;min-height:40px}
.list .item+.item{border-top:1px solid var(--hair)}.links .item{grid-template-columns:auto 1fr auto}.links .item span:nth-child(2){text-align:right}
.find{padding:8px 24px}.find .grp{padding:16px 0}.find .grp+.grp{border-top:1px solid var(--hair)}.find .grp>.label{margin-bottom:8px}
.find .item{min-height:44px}.find .item .n{font-variant-numeric:tabular-nums;font-weight:500;min-width:56px;text-align:right}
.cta{margin-top:40px;padding:28px 32px;display:flex;align-items:center;gap:24px;background:var(--s3)}.cta div{flex:1}.cta p{color:var(--soft);margin-top:4px}.cta .tips{margin:12px 0 0;padding-left:18px;color:var(--soft);font-size:14px;line-height:1.6}
details{margin-top:12px}summary{cursor:pointer;color:var(--soft);min-height:44px;display:flex;align-items:center}
@media (max-width:760px){.wrap{padding:0 16px 56px}.hero,.duo,.duo.even,.wins{grid-template-columns:1fr}.since{columns:1}
.score{padding:26px 22px}.score .big{font-size:96px}.share{grid-template-columns:1fr}.cta{flex-direction:column;align-items:flex-start}
.find .item{grid-template-columns:1fr auto;gap:4px 12px;padding:6px 0}.find .item .chip{display:none}
.find .item .chip.good{display:inline-flex;grid-column:1/-1;justify-self:start}}
"""
STORY_CSS = """
html,body{width:1080px;height:1920px;overflow:hidden}.c{position:relative;z-index:1;height:100%;padding:120px 96px 104px;display:flex;flex-direction:column}
.light{position:absolute;background:radial-gradient(70% 45% at 20% 0%,rgb(127 220 255/.10),transparent 70%),radial-gradient(50% 30% at 100% 100%,rgb(127 220 255/.05),transparent 70%)}
.grain{position:absolute}.k{font-size:34px;color:var(--soft)}.big{font:500 400px/.85 Geist,sans-serif;letter-spacing:-.05em;margin:64px 0 0 -14px}
.of{font:500 56px Geist,sans-serif;color:var(--dim);letter-spacing:-.02em;margin-top:18px;display:flex;align-items:center;gap:22px}
.grade{display:inline-flex;align-items:center;height:64px;padding:0 26px;border-radius:999px;background:var(--ice-tint);color:var(--ice);font-size:34px}
h1{font:500 64px/1.1 Geist,sans-serif;letter-spacing:-.03em;margin-top:88px;max-width:16ch}.parts{margin-top:88px;display:grid;gap:40px}
.p{display:grid;grid-template-columns:1fr auto;gap:16px;font-size:34px;color:var(--soft)}.p b{font-weight:500;color:var(--text)}
.p .bar{grid-column:1/-1;height:14px}.p .bar i.low{background:var(--gold)}
.next{margin-top:96px;padding:40px 44px;border-radius:28px;background:var(--s2);box-shadow:var(--lift);display:grid;gap:14px}
.next span{font-size:30px;color:var(--soft)}.next b{font:500 56px/1.1 Geist,sans-serif;letter-spacing:-.025em}.next b em{font-style:normal;color:var(--ice)}
.foot{margin-top:auto;display:flex;align-items:center;gap:20px;font-size:30px;color:var(--dim)}.foot img{width:56px;height:56px}.foot span:last-child{margin-left:auto}
"""
WIDE_CSS = """
html,body{width:1200px;height:630px;overflow:hidden}.c{position:relative;z-index:1;height:100%;padding:64px 72px;display:grid;grid-template-columns:1fr 440px;gap:64px}
.light{position:absolute;background:radial-gradient(60% 70% at 10% 0%,rgb(127 220 255/.10),transparent 70%)}.grain{position:absolute}
.l{display:flex;flex-direction:column;justify-content:center}.k{font-size:20px;color:var(--soft)}.row{display:flex;align-items:flex-end;gap:22px;margin-top:18px}
.big{font:500 220px/.82 Geist,sans-serif;letter-spacing:-.05em;margin-left:-8px}.of{padding-bottom:14px;display:grid;gap:12px;font:500 30px Geist,sans-serif;color:var(--dim)}
.grade{justify-self:start;display:inline-flex;align-items:center;height:40px;padding:0 16px;border-radius:999px;background:var(--ice-tint);color:var(--ice);font-size:22px}
h1{font:500 34px/1.15 Geist,sans-serif;letter-spacing:-.025em;margin-top:40px;max-width:18ch}.next{margin-top:24px;font-size:22px;color:var(--soft)}.next b{font-weight:500;color:var(--ice)}
.r{display:flex;flex-direction:column;justify-content:center;gap:34px}.p{display:grid;grid-template-columns:1fr auto;gap:12px;font-size:22px;color:var(--soft)}
.p b{font-weight:500;color:var(--text)}.p .bar{grid-column:1/-1;height:10px}.p .bar i.low{background:var(--gold)}
.foot{display:flex;align-items:center;gap:12px;font-size:18px;color:var(--dim);margin-top:8px}.foot img{width:32px;height:32px}.foot span:last-child{margin-left:auto}
"""
