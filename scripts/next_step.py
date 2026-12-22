# Generated from Vault Architect: the next release overwrites changes made here.
"""The free auditor's next step: its closing card and suggestions.

last_line: the report's closing card, built from this audit and the ones before it: their biggest finding with its own number
(the headline), where it went since the earlier audits, and what Vault Architect does about it.
pointers: from the 5th audit, findings present in 4 of the last 5 get a suggestion of what Vault Architect can do, two at most."""
import html

# win key -> (finding as the report counts it, headline for one, headline for more, what Vault Architect gives them)
PAIN = {
    "links_ok": ("Broken links", "{n} link in your notes leads nowhere", "{n} links in your notes lead nowhere",
                 "Vault Architect fixes them and keeps your vault in order."),
    "reach_3_hops": ("Notes out of reach from your entry note", "{n} note is out of your agent's reach",
                     "{n} of your notes are out of your agent's reach",
                     "Vault Architect sorts your vault and builds the structure your agent finds its way by."),
    "orphan_ok": ("Notes nothing links to", "{n} note your agent only finds by luck", "{n} notes your agent only finds by luck",
                  "Vault Architect sorts your vault from your note titles, so these notes get a place."),
    "moc_coverage": ("Folders without an index note", "{n} folder your agent reads blind", "{n} folders your agent reads blind",
                     "Vault Architect builds your folder indexes and keeps them tidy."),
    "size_ok": ("Oversized notes", "{n} note too big for your agent to read whole", "{n} notes too big for your agent to read whole",
                "Vault Architect splits them into smaller notes."),
    "dup_ok": ("Notes that share a name", "{n} note shares its name with another", "{n} notes share a name with another",
               "Vault Architect finds the duplicates and asks you before it acts."),
}  # no stub line: Vault Architect has no feature for stubs, so a stub win falls through to the next one
# Every Vault Architect line here says only what the product does today.
NO_ENTRY = ("Your agent has no note to start from", "Vault Architect's setup builds the structure your agent starts from.")
GOOD = ("Your vault is in great shape", "Vault Architect keeps it in order.")


def _trend(counts, n):
    """Where the count went over the logged audits, oldest first, the last one being now."""
    if len(counts) < 2:
        return ""
    prev = counts[-2]
    if n > prev:
        return f"Up from {prev:,} last audit. "
    if n < prev:
        return f"Down from {prev:,} last audit. "
    k = 1
    while k < len(counts) and counts[-1 - k] == n:
        k += 1
    return f"The same {n:,} for {k} audits running. " if k >= 3 else "The same as last audit. "


def last_line(c, d):
    """(headline, text) for the closing card."""
    keys = [w["key"] for w in c["wins"]]
    if "reach_3_hops" in keys and not d.get("entries"):
        return NO_ENTRY
    trail = c["trail"]
    for key in keys:
        if key not in PAIN:
            continue
        label, one, many, result = PAIN[key]
        n = trail[-1]["kinds"][label]
        if not n:
            continue
        return (one if n == 1 else many).format(n=f"{n:,}"), _trend([t["kinds"][label] for t in trail], n) + result
    return GOOD


# (name shown, does this audit have it, what Vault Architect can do): stub notes get no line
POINTERS = [
    ("Broken links", lambda t: t["kinds"]["Broken links"] > 0, "Vault Architect can fix them and keep your vault in order."),
    ("Notes your agent can't reach", lambda t: t["kinds"]["Notes nothing links to"] + t["kinds"]["Notes out of reach from your entry note"] > 0,
     "Vault Architect can sort your vault from your note titles, so they get a place."),
    ("Folders without an index note", lambda t: t["kinds"]["Folders without an index note"] > 0,
     "Vault Architect can build your folder indexes and keep them tidy."),
    ("Oversized notes", lambda t: t["kinds"]["Oversized notes"] > 0, "Vault Architect can split them into smaller notes."),
    ("Notes that share a name", lambda t: t["kinds"]["Notes that share a name"] > 0,
     "Vault Architect can find the duplicates and the notes that contradict each other, and asks you before it acts."),
    ("Notes gone quiet", lambda t: t.get("stale") is not None and t.get("notes") and t["stale"] >= .25 * t["notes"],
     "Vault Architect can find the outdated notes, and asks you before it acts."),
    ("Your agent's boot file", lambda t: t["parts"].get("boot_ok", 1) < .8 or "Boot file (CLAUDE.md / AGENTS.md)" in t["wiring"],
     "Vault Architect can set up your agent's rules so they hold in every session."),
    ("Your agent's wiring", lambda t: any(w in t["wiring"] for w in ("Entry index note", "Knowledge Base", "Checkpoint rule in boot/entry")),
     "Vault Architect can set up checkpoints, so your agent saves what the next session needs and keeps its fixes."),
]
# which pointer repeats which last-line finding
SAME = {"links_ok": "Broken links", "orphan_ok": "Notes your agent can't reach", "reach_3_hops": "Notes your agent can't reach",
        "moc_coverage": "Folders without an index note", "size_ok": "Oversized notes", "dup_ok": "Notes that share a name"}


def all_pointers(last5):
    return [f"{name}, in {sum(map(has, last5))} of your last 5 audits: {line}" for name, has, line in POINTERS
            if sum(map(has, last5)) >= 4]


def pointers(c):
    if len(c["trail"]) < 5:
        return []
    led = next((SAME[w["key"]] for w in c["wins"] if w["key"] in PAIN), None)
    return [p for p in all_pointers(c["trail"][-5:]) if not p.startswith(led or "\0")][:2]


def cta(c, d):
    from vault_scan import next_step_url  # the free scanner's: only there next to this file
    head, text = last_line(c, d)
    tips = "".join(f"<li>{html.escape(p)}</li>" for p in pointers(c))
    return (f'<div class="card cta"><div><h2>{html.escape(head)}</h2><p>{html.escape(text)}</p>'
            + (f'<ul class="tips">{tips}</ul>' if tips else "") + '</div>\n'
            f'<a class="btn main" href="{html.escape(next_step_url(d))}">Get Vault Architect</a></div>')


def render(c, d):
    """The same for the printed card: the last line, then the suggestions."""
    head, text = last_line(c, d)
    L = ["", "## Next step", f"{head}. {text}"]
    L += [f"- {p}" for p in pointers(c)]
    return "\n".join(L)
