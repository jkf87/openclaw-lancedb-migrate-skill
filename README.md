# OpenClaw LanceDB Migrate Skill

Codex/OpenClaw skill for setting up `memory-lancedb`, importing old `memory-core` SQLite chunks into LanceDB, repairing vector dimension mismatches, and cleaning the legacy `memory-core` config warning with rollback support.

## Install

Clone this repository into a Codex skill root:

```bash
mkdir -p ~/.codex/skills
git clone https://github.com/jkf87/openclaw-lancedb-migrate-skill.git ~/.codex/skills/openclaw-lancedb-migrate
```

Then start a new Codex/OpenClaw session so the skill catalog reloads.

## Basic Onboarding

Check the active OpenClaw CLI:

```bash
which openclaw
openclaw --version
openclaw config validate
```

Confirm LanceDB is selected:

```bash
openclaw config get plugins.slots.memory --json
openclaw config get plugins.entries.memory-lancedb --json
openclaw plugins list
```

Expected memory slot:

```json
"memory-lancedb"
```

Confirm the `ltm` command surface:

```bash
openclaw ltm --help
```

Expected commands include:

```text
import-memory-core
list
query
search
stats
```

## OpenClaw LTM Commands

Show memory count:

```bash
openclaw ltm stats
```

List recent memories:

```bash
openclaw ltm list --limit 5 --order-by-created-at
```

Vector search:

```bash
openclaw ltm search "코난쌤" --limit 3
```

Non-vector query:

```bash
openclaw ltm query --limit 5
```

Preview SQLite import:

```bash
openclaw ltm import-memory-core --all --dry-run
```

Import all old memory-core SQLite chunks:

```bash
openclaw ltm import-memory-core --all --batch-size 1000
```

Import one SQLite database:

```bash
openclaw ltm import-memory-core --db ~/.openclaw/memory/agasa.sqlite --dry-run
openclaw ltm import-memory-core --db ~/.openclaw/memory/agasa.sqlite
```

## Skill Script

From this repository:

```bash
python3 scripts/migrate.py --dry-run
python3 scripts/migrate.py --apply
```

Common options:

```bash
python3 scripts/migrate.py --dry-run --limit 10
python3 scripts/migrate.py --apply --batch-size 1000
python3 scripts/migrate.py --apply --db ~/.openclaw/memory/agasa.sqlite
```

## Repair Vector Dimension Mismatch

If search fails with:

```text
No vector column found to match with the query vector dimension: 1024
```

then the LanceDB table was created with a different vector dimension than the active embedding provider. `stats` and `list` can still work while vector search fails.

Rebuild LanceDB from the old SQLite chunks:

```bash
python3 scripts/migrate.py --dry-run
python3 scripts/migrate.py --apply --rebuild-lancedb
openclaw ltm search "코난쌤" --limit 3
```

The old LanceDB directory is moved aside, not deleted:

```text
~/.openclaw/memory/lancedb-backup-YYYYMMDDTHHMMSS
```

## Remove Memory-Core Config Warning

After successful migration, this warning is optional to clean:

```text
plugins.entries.memory-core: plugin disabled (memory slot set to "memory-lancedb") but config is present
```

Clean it with backup:

```bash
python3 scripts/migrate.py --apply --cleanup-memory-core-warning
```

Manual equivalent:

```bash
mkdir -p ~/.openclaw/backups
openclaw config get plugins.entries.memory-core --json > ~/.openclaw/backups/memory-core-entry-YYYYMMDDTHHMMSS.json
openclaw config unset plugins.entries.memory-core
openclaw config validate
openclaw ltm stats
```

## Rollback

Restore the old `memory-core` config entry from backup:

```bash
openclaw config patch --file ~/.openclaw/backups/memory-core-entry-YYYYMMDDTHHMMSS.json
openclaw config validate
```

Switch the memory slot back only if you explicitly want to stop using LanceDB:

```bash
openclaw config set plugins.slots.memory '"memory-core"' --strict-json
openclaw config validate
```

If you rebuilt LanceDB and need the previous LanceDB directory, move the backup back manually after stopping any OpenClaw process that might be using it:

```bash
mv ~/.openclaw/memory/lancedb ~/.openclaw/memory/lancedb-new
mv ~/.openclaw/memory/lancedb-backup-YYYYMMDDTHHMMSS ~/.openclaw/memory/lancedb
```

## Validation Checklist

```bash
openclaw config validate
openclaw ltm stats
openclaw ltm search "코난쌤" --limit 3
```

Successful migration means:

- `openclaw ltm stats` reports a nonzero memory count.
- `openclaw ltm search ...` returns JSON results without vector dimension errors.
- The memory-core warning is gone if cleanup was requested.
