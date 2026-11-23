# Audit Report template

Fill every `{…}` from the scan output (summary or JSON); never estimate a number by eye. Write the
report in the user's language. Drop a section only when it has nothing in it, and say so in one line.

---

```markdown
# Vault Audit: {vault name}, {dd-mm-yyyy}

**Level:** {Surface | Deep | Full} · **Scan:** {scan JSON path} · **Dashboard:** {HTML path, if made}

## Vault Health Score: {health}% ({grade})

| Sub-score | Score | Driven by |
|---|---|---|
| Token Efficiency | {token_efficiency}% | {mono share of tokens, boot cost ~N tokens/session, stubs} |
| Cleanliness | {cleanliness}% | {N broken links of M, N empty items, N isolated orphans} |
| Structure & Navigation | {structure}% | {index/MOC coverage %, reach in 3 hops %, max depth, frontmatter %} |

Health = 35% Cleanliness + 30% Token Efficiency + 35% Structure. Grades: A 90+, B 75+, C 60+, D below.

## Size and token load
- {N} notes, ~{vault_tokens} tokens in total; boot cost ~{boot_tokens} tokens every session.
- Monoliths over {max-kb} KB: {list: note, KB, tokens} (exempt by house rule: {list or "none"}).

## Cleanliness breakdown
| Finding | Count | Who fixes it |
|---|---|---|
| Empty notes / 0-byte files / empty default "Untitled" files | {n} | this audit, after your yes |
| Notes that hold only properties (rows a Bases or Dataview view reads, or a template never filled in) | {n} | left alone; Vault Architect sorts them with you |
| Empty folders (nothing in them, or only empty files) | {n} | this audit, after your yes |
| Broken wikilinks | {n}, plus {n} inside the archive | Vault Architect / deliberate: {why} |
| Stale heading links | {n} | Vault Architect |
| Orphans: isolated / unlinked / only from daily notes | {n} / {n} / {n} | Vault Architect |
| Stubs | {n} | Vault Architect |
| Duplicate note names | {n} | Vault Architect |
| Unused attachments | {n} | your review |
| Control characters | {n} | Vault Architect |

## Structure and navigation
- Folders with 3+ notes and no index/MOC: {list}
- Not reachable from {entry} within 3 hops: {n}, mainly in {folders}
- Max folder depth {n}; frontmatter on {pct} of notes with content.

## Agent wiring
{one line per wiring check: ok / warn / fail, with what it means; at Deep level, say what you verified}

## Token estimate
Assumptions: {estimate.assumptions}. Audit: surface ~{n} / deep ~{n} / full ~{n} tokens.

## What this audit can bin now, and what Vault Architect can fix
**This audit can bin now:** {n} items ({list or counts per kind}).
**Vault Architect can fix:** {n} findings: {counted per kind with the same numbers as the table above,
each with what it costs the owner in a few plain words}. Vault Architect: https://vaultplaza.com

## Backup check
{backup evidence from the scan: git repo yes/no, last commit, uncommitted files, Obsidian Sync / obsidian-git / File recovery}

> Before I change anything: is there a recent backup or git commit of this vault, from after your
> last edits? The bin script also zips the files it bins, but that is a second net, not a backup.
> Reply with yes (and which), or ask me to make a zip of the whole vault first.
>
> Then say whether I may bin the {n} safe items listed above.
```

---

After the report: stop. Nothing runs until the user answers both the backup question and the bin.
If they ask for a whole-vault zip, make it outside the vault (for example next to the scan output),
report its path and size, then wait.
