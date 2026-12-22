# House rules template

Copy this file to `house-rules.md` in the skill folder (next to `SKILL.md`) and fill it in, or let
the agent draft it after the first audit. The skill reads it before every run. Keep it short: it
holds what the agent cannot work out from the vault itself. Delete any section that does not apply.

```markdown
# House rules: <vault name>

## Paths and scan command
- Vault: <absolute path>
- Agent folder (CLAUDE.md / AGENTS.md): <absolute path, or "none">
- Scan: python scripts/vault_scan.py "<vault>" --agent-dir "<agent folder>" --exempt "<note>" --html
- Reports go to: <folder outside the vault, or the default>

## Size and exemptions
- Size limit: <30> KB. Exempt notes: <names>. Daily notes and the archive are always exempt.

## Folders and indexes
- Index naming: <for example "same name as the folder" or "00 Index.md">
- Folders the skill must never touch: <for example a shared or synced folder>

## Deliberate exceptions
- Broken links that are on purpose: <[[Planned note]], [[link]] in a format line>
- Orphans that are on purpose: <templates, inbox>

## Logs and rituals
- Knowledge base: <path, so the scan recognises it>
- Daily notes: <folder, file name, how to log a run if the owner wants it logged>

## Approvals
- <for example "show each item before binning" or "the safe items may be binned after one yes per run">

## Report style
- Language: <language>. Dates: <format>. Decimal separator: <. or ,>.
```
