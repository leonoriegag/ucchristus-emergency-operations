# Skill Mirror Maintenance

This document describes the Windows-compatible skill mirrors used so Cursor and Claude Code can discover LIDR Specboot skills without symbolic links.

The copies are a **controlled compatibility exception**. They do not replace the original LIDR symlink design. When a machine can create relative symbolic links, the original `sync-agent-symlinks` workflow remains the intended LIDR mechanism.

## Why the mirrors exist

Cursor discovers project skills only from:

`.cursor/skills/<name>/SKILL.md`

On this Windows environment, relative symlinks cannot be created without Developer Mode or elevation. Git also stored the previous mirror entries as plain text files containing `../../ai-specs/skills/<name>`, which Cursor cannot load as skills.

Byte-identical directory copies under `.cursor/skills/` and `.claude/skills/` restore discovery without administrator privileges and remain versionable on GitHub.

## Canonical source

`ai-specs/skills/` is the only editable source.

Never edit files under `.cursor/skills/` or `.claude/skills/` by hand. Those trees are generated artifacts. If a workflow needs to change, change the canonical `SKILL.md` and attachments first, then regenerate the mirrors.

## Generated directories

| Path | Purpose |
|------|---------|
| `ai-specs/skills/` | Canonical LIDR skills (source of truth) |
| `.cursor/skills/` | Generated copies for Cursor discovery |
| `.claude/skills/` | Generated copies for Claude Code discovery |

Agent role files stay in `ai-specs/agents/` and are **not** copied into `.cursor/agents/` or `.claude/agents/`. Copying them would register them as native Cursor subagents and change their original LIDR responsibilities.

## How to synchronize

Run from any directory. The script resolves the repository root from its own location.

PowerShell / Cursor integrated terminal:

```powershell
python ai-specs/scripts/sync-skill-mirrors.py sync
```

With the project virtual environment:

```powershell
.\.venv\Scripts\python.exe ai-specs/scripts/sync-skill-mirrors.py sync
```

The command:

1. Reads `ai-specs/skills/`.
2. Requires each skill directory to contain `SKILL.md`.
3. Compares existing mirrors against the canonical tree.
4. Stops without overwriting if a mirror has extra files or local content changes.
5. Replaces safe text pointer files (`../../ai-specs/skills/<name>`) with complete directory copies.
6. Copies missing files into otherwise matching mirror directories.

It never creates symbolic links or junctions. Running `sync` twice with an unchanged source is a no-op besides reporting integrity.

## How to verify integrity

```powershell
python ai-specs/scripts/sync-skill-mirrors.py check
python ai-specs/scripts/sync-skill-mirrors.py report
```

`check` and `report` walk both mirrors without following symlinks and compare SHA-256 hashes of every regular file.

Exit codes:

| Code | Meaning |
|------|---------|
| `0` | Every mirrored file matches the canonical hash |
| `1` | Missing, extra, or divergent files, or unsafe local mirror edits |
| `2` | Configuration or filesystem error (missing canonical tree, unreadable file, unexpected symlink) |

## How to interpret errors

- **missing from mirror**: the canonical file is not in the generated tree. Run `sync` if the mirror has no local edits.
- **extra file in mirror**: something exists only in the generated tree. Treat it as a local change. Do not run `sync` until you decide whether to keep, move, or delete that file.
- **content differs**: a mirrored file was edited. Restore it from `ai-specs/skills/` or move the intended change into the canonical skill, then sync.
- **text pointer, not a skill directory**: the old Git placeholder file is still present. `sync` replaces it when it contains exactly `../../ai-specs/skills/<name>`.
- **Refusing to overwrite local mirror changes**: `sync` aborted to protect local edits. Inspect the listed paths before retrying.

## Accidental edits in a mirror

1. Do not keep working in `.cursor/skills/` or `.claude/skills/`.
2. If the change was intended, copy it into `ai-specs/skills/<name>/` and then run `sync`.
3. If the change was accidental, restore the mirrored file from the canonical path (or delete the extra file) and run `check`.
4. `sync` will not silently overwrite divergent mirrored files.

## Adding a new skill

1. Create `ai-specs/skills/<name>/SKILL.md` (and any attachments) only under `ai-specs/skills/`.
2. Run `python ai-specs/scripts/sync-skill-mirrors.py sync`.
3. Run `python ai-specs/scripts/sync-skill-mirrors.py check`.
4. Commit the canonical skill **and** both generated mirrors together.

Do not add a skill only under `.cursor/skills/`.

## Updating an existing skill

1. Edit files only in `ai-specs/skills/<name>/`.
2. Run `sync`, then `check`.
3. Commit canonical files and regenerated mirrors in the same change.

## Why not `sync-agent-symlinks`

`ai-specs/skills/sync-agent-symlinks/` is the original LIDR skill for **relative symlinks** from `.claude/skills/` and `.cursor/skills/` to `ai-specs/skills/`.

That skill:

- Treats a real directory in a mirror as a **conflict** and will not replace it.
- Instructs `ln -s`, which this Windows session cannot create without extra privileges.
- Must remain unchanged as the original LIDR workflow.

Use `ai-specs/scripts/sync-skill-mirrors.py` only for these generated copies. Do not run `sync-agent-symlinks` to manage the copied trees; it would classify them as conflicts and would not keep Cursor discovery working on this machine.

## Related configuration

Cursor already loads project standards from `.cursor/rules/use-base-rules.mdc` → `docs/base-standards.md`. That rule is independent of the skill mirrors.
