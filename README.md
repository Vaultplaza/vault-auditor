# Vault Auditor

A free agent skill for **Claude Code** on **Windows** that audits and scores your local vault,
so you see how well an AI agent can work from it, and bins the clutter that is safe to remove.

It audits first and changes nothing until you approve. Every number in its report (scores, counts,
token estimates) comes from a script, not from the model's guess.

Works with Obsidian.

## What it does

- **Vault Health Score (0-100%)** with three sub-scores: Token Efficiency, Cleanliness, and
  Structure & Navigation. The formulas are below and in `scripts/vault_scan.py`.
- **Cleanliness scan:** broken wikilinks and heading links, empty notes (no text and no property with a value),
  empty folders, default "Untitled" files, orphans (isolated, unlinked, or only linked from daily
  notes), stubs, duplicate note names, unused attachments, control characters.
- **Token view:** total tokens in the vault, the **boot cost** (what an agent loads every session),
  oversized notes, and a token estimate for each audit level before it runs.
- **HTML dashboard** (`--html`): score gauges, largest notes, findings, agent wiring, folder table.
  Self-contained, works offline, follows light and dark mode.
- **Three audit levels:** Surface (scan summary only, ~2k tokens), Deep (plus indexes, boot files,
  config), Full (plus every flagged note).
- **Agent wiring check:** entry index, boot file (`CLAUDE.md` / `AGENTS.md`) and whether they are
  in sync, knowledge base, checkpoint rule, Claude Code hooks, daily notes, and
  Obsidian's "auto-update links" setting. It also checks that the wiring works: every script a hook
  names exists, the hooks' own tests pass (`--run-tests`), and script paths named in your notes still exist.
- **Safe clean-out:** after your yes, it bins empty notes (no text and no property with a value), 0-byte files and empty "Untitled" files
  that nothing links to, and removes empty folders. Nothing else in your vault changes.
- **Since last time:** every audit is kept on your PC, so the next one shows what got better, what got worse and which notes changed.
- **Score over time:** your Vault Health and each finding across your audits, plus the notes that have gone quiet and your streak of fixes.
- **Report and share cards** (`--html`): one page with your scores, findings and favorite notes, plus two cards to post your score and a one-line badge for a README or post. The cards show the score only.
- **A closing line about your vault:** your biggest problem with your own number and where it is heading. From the fifth audit it adds what helps with the problems that keep coming back.
- **Weekly audit:** on unless you turn it off. Your score over time fills itself, without using tokens and with no note changed.

Everything else the audit finds, such as broken links, orphans, oversized notes and missing indexes,
is listed with what it costs you. Vault Architect fixes those: https://vaultplaza.com

## Requirements

- Windows 10 or 11. Tested on Windows 11.
- Python 3.13 or newer, standard library only (no packages). Tested on Python 3.13 and 3.14.
- Claude Code.
- Optional: `git` (the scan reports the last commit as backup evidence), `send2trash` (used for
  binning when installed; otherwise PowerShell reaches the system bin).

## Install

### As a plugin (Claude Code, updates itself)

In Claude Code, type:

```
/plugin install vault-auditor --marketplace Vaultplaza/vault-auditor
```

On an older Claude Code, add the marketplace first:

```
/plugin marketplace add Vaultplaza/vault-auditor
/plugin install vault-auditor@vault-auditor
```

Get a newer version later with `/plugin update vault-auditor@vault-auditor`.

### As a skill folder (Claude Code, Codex, other agents)

The skill is one folder, `vault-auditor/`. Claude Code reads `~/.claude/skills/` (all
projects) or `.claude/skills/` inside a project. In PowerShell:

```powershell
New-Item -ItemType Directory -Force "$HOME\.claude\skills" | Out-Null
git clone https://github.com/Vaultplaza/vault-auditor "$HOME\.claude\skills\vault-auditor"
```

No git: on the GitHub page click **Code → Download ZIP** and unpack it so the folder is named
`vault-auditor`. Update a clone later with `git pull` inside the folder. Start a new
session afterwards so the skill is picked up.

### Check the install

```powershell
python "$HOME\.claude\skills\vault-auditor\tests\selftest.py"
```

Installed as a plugin: ask Claude to run the Vault Auditor self-test.

It builds a throwaway vault, runs both scripts on it and prints `OK`. Your own vault is not touched.

## Use

Ask in plain words; the skill triggers on vault audit requests:

- "Audit my Obsidian vault at C:\Users\me\Documents\MyVault and give me the health score."
- "Do a deep audit and show me the dashboard."
- "Clear out the empty notes and folders in my vault."

What happens every time:
1. **Audit.** The agent reads your vault's own rules, runs the scan and writes the Audit Report.
2. **Stop.** It asks whether you have a recent backup or git commit, and whether it may bin the safe
   items it found. Nothing changes before you answer.
3. **Bin.** It shows a dry run, bins the items with a backup zip, re-scans and reports the score
   change, then tells you the undo command.

### Run the scripts yourself

```powershell
python scripts\vault_scan.py C:\Users\me\Documents\MyVault --html
python scripts\vault_scan.py C:\Users\me\Documents\MyVault --compare C:\Users\me\Documents\.vault-architect\MyVault\scan-2026-11-08_120000.json
python scripts\vault_apply.py C:\Users\me\Documents\MyVault plan.json
python scripts\vault_apply.py C:\Users\me\Documents\MyVault plan.json --apply
```

Scan and backup files go to `.vault-architect\<vault name>\` next to the vault (outside it, so they
never show up in Obsidian), one new file per run. The plan format is in the docstring of
`scripts\vault_apply.py`. To undo, run `vault_apply.py <vault> --undo <backup zip>`: it puts the
binned files and removed folders back, and the copies in the bin stay there. Undo refuses when a
file of the same name exists again; add `--force` only when you want that file replaced.

Useful scan flags: `--agent-dir` (folder with `CLAUDE.md`/`AGENTS.md`), `--entry` (your home
note), `--exempt` (notes allowed to be big), `--max-kb` (size limit, default 30),
`--chars-per-token` (default 4; about 3.5 suits Dutch, German or code-heavy vaults).

## Make it yours: house-rules.md

Every vault has its own conventions. Put yours in `house-rules.md` next to `SKILL.md` (template:
`references\house-rules-template.md`): paths, scan flags, notes that may be big, broken links that
are on purpose, folders the skill must never touch. The skill reads it before every run, and offers
to draft it for you after the first audit. `house-rules.md` is listed in `.gitignore`.

## Scoring

All parts are 0 to 1, then weighted:

| Score | Formula |
|---|---|
| Cleanliness | 45% links (1 - 10 x broken/total) + 25% junk (1 - 5 x empty items/notes) + 30% orphans (1 - (isolated + 0.5 x unlinked)/notes with content) |
| Token Efficiency | 50% share of tokens not in oversized notes + 30% boot cost (full marks up to 8k tokens, zero at 40k) + 20% stubs (1 - 2 x stubs/notes with content) |
| Structure & Navigation | 30% folders with an index/MOC + 35% notes reachable within 3 links of the entry note + 15% depth (penalty past 3 levels) + 10% frontmatter coverage (of notes with content) + 10% unique note names |
| **Vault Health** | 35% Cleanliness + 30% Token Efficiency + 35% Structure & Navigation |

Grades: A 90+, B 75+, C 60+, D below. Daily notes, templates, the archive folder and empty notes
are left out of the orphan, stub, reach, index and size checks, so binning empty notes together with
the folders they leave empty never lowers a score. Token figures assume characters / 4 and are estimates, not
measurements.

## Safety

- Nothing changes without your approval, and the agent asks about backups first, every time.
- Only empty notes, 0-byte files, empty "Untitled" files and empty folders can be removed, and only
  when nothing links to them. Anything with content is never touched.
- Binning follows Obsidian's own trash setting: the system bin, or the vault's `.trash` folder.
- Every bin run zips the files it bins first; undo puts them back.

## Files

```
vault-auditor/
  SKILL.md                          protocol, levels, rules (loaded when the skill triggers)
  references/report-template.md     Audit Report layout (loaded at report time)
  references/house-rules-template.md
  scripts/vault_scan.py             scanner, scores, token estimates, dashboard
  scripts/vault_apply.py            bins the approved safe items, with backup and undo
  tests/selftest.py                 self-check on a throwaway vault
  .claude-plugin/                   plugin and marketplace manifests
```

## Uninstall

Plugin: `/plugin uninstall vault-auditor@vault-auditor`. Skill folder: delete it from
`~/.claude/skills/`. Scan output lives in `.vault-architect\` next to your
vault; delete that too if you don't want the history.

## License

PolyForm Shield 1.0.0, see `LICENSE`: free to use, change and share, also at work; not for building a product that competes with it.

## More free tools from Vault Plaza

- **[Night Shift](https://github.com/Vaultplaza/night-shift):** Go to sleep. Wake up to finished work.
- **[Shortcuts](https://github.com/Vaultplaza/shortcuts):** Type two letters. Your agent does the whole job.
