---
name: openclaw-lancedb-migrate
description: Set up and verify OpenClaw memory-lancedb, then migrate existing memory-core SQLite chunk databases into LanceDB. Use when the user asks to switch OpenClaw long-term memory from memory-core/SQLite to memory-lancedb, index old memories, run `openclaw ltm import-memory-core`, repair a missing import command, or validate LanceDB memory stats.
---

# OpenClaw LanceDB Migrate

## Workflow

1. Locate the active CLI with `which openclaw` and record `openclaw --version`.
2. Check plugin state with `openclaw plugins list` and confirm `memory-lancedb` is enabled.
3. Check memory state with `openclaw ltm stats`.
4. Check whether the import command exists with `openclaw ltm --help`.
5. If `import-memory-core` exists, run `scripts/migrate.py --dry-run` first.
6. If the dry-run counts look reasonable, run `scripts/migrate.py --apply`.
7. Verify with `openclaw ltm stats`, `openclaw ltm list --limit 5 --order-by-created-at`, and one real vector search such as `openclaw ltm search "test" --limit 3`.
8. If `plugins.entries.memory-core ... config is present` still appears and the user wants clean output, back up `plugins.entries.memory-core` before unsetting it.

Treat the warning below as informational when the user intentionally selected LanceDB:

```text
plugins.entries.memory-core: plugin disabled (memory slot set to "memory-lancedb") but config is present
```

It means old memory-core config remains in the file, but `plugins.slots.memory` points to `memory-lancedb`.

## Missing Import Command

If `openclaw ltm import-memory-core` is missing, determine which plugin is active:

```bash
openclaw plugins list
```

For external installs, the active source usually looks like:

```text
~/.openclaw/npm/node_modules/@openclaw/memory-lancedb/dist/index.js
```

Prefer updating or installing a memory-lancedb version that includes `import-memory-core`. If working from an OpenClaw checkout, add the command to `extensions/memory-lancedb/index.ts`, rebuild, and reinstall the plugin. Avoid linking an older OpenClaw checkout over a newer global CLI unless config compatibility is verified.

## Migration Script

Use the bundled script to normalize the common path:

```bash
python3 scripts/migrate.py --dry-run
python3 scripts/migrate.py --apply
```

Useful options:

- `--db PATH`: import one memory-core SQLite file.
- `--all`: import every `*.sqlite` file in the OpenClaw memory directory. This is the default when no `--db` is given.
- `--limit N`: preview or import only N chunks per SQLite file.
- `--batch-size N`: pass a batch size to the OpenClaw import command.
- `--openclaw PATH`: use a specific OpenClaw executable.
- `--rebuild-lancedb`: before `--apply`, move the current LanceDB directory to a timestamped backup and import into a fresh table. Use this when vector search fails with an embedding dimension mismatch.
- `--cleanup-memory-core-warning`: back up and unset `plugins.entries.memory-core` after successful LanceDB migration so the disabled-plugin warning disappears.

The script delegates writes to `openclaw ltm import-memory-core`; it does not implement a separate LanceDB writer. This keeps schema behavior owned by the OpenClaw plugin.

## Validation

A successful migration has all of these:

- `openclaw ltm --help` lists `import-memory-core`.
- Dry-run JSON reports expected `planned` counts.
- Apply JSON reports `imported == planned` for valid files.
- `openclaw ltm stats` reports a nonzero `Total memories`.

If a file has `skipped > 0`, inspect whether its `chunks.embedding` values are malformed or have a different vector dimension than the active memory-lancedb embedding configuration.

## Dimension Mismatch Repair

If vector search fails with an error like:

```text
No vector column found to match with the query vector dimension: 1024
```

then `openclaw ltm stats` and `openclaw ltm list` may still work, but vector search is broken because the LanceDB table was created with a different vector dimension than the current embedding provider.

Confirm the active embedding config:

```bash
openclaw config get plugins.entries.memory-lancedb --json
```

Repair by rebuilding the LanceDB table from the existing SQLite chunks:

```bash
python3 scripts/migrate.py --dry-run
python3 scripts/migrate.py --apply --rebuild-lancedb
openclaw ltm search "코난쌤" --limit 3
```

`--rebuild-lancedb` does not delete the old LanceDB directory. It moves it to:

```text
<dbPath>-backup-YYYYMMDDTHHMMSS
```

Use the rebuilt table only after `openclaw ltm search ...` succeeds. If search still fails, check whether the SQLite chunk embeddings and the active query embedding provider produce the same dimension.

## Memory-Core Warning Cleanup And Rollback

The warning:

```text
plugins.entries.memory-core: plugin disabled (memory slot set to "memory-lancedb") but config is present
```

means `plugins.slots.memory` selects `memory-lancedb`, but a `plugins.entries.memory-core` config block remains. After migration succeeds, remove the warning without losing rollback data:

```bash
openclaw config get plugins.entries.memory-core --json
mkdir -p ~/.openclaw/backups
openclaw config get plugins.entries.memory-core --json > ~/.openclaw/backups/memory-core-entry-YYYYMMDDTHHMMSS.json
openclaw config unset plugins.entries.memory-core
openclaw config validate
openclaw ltm stats
```

The bundled script can do this after backing up the entry:

```bash
python3 scripts/migrate.py --dry-run
python3 scripts/migrate.py --apply --cleanup-memory-core-warning
```

To roll back the memory-core entry later, patch the backup JSON back into the config:

```bash
openclaw config patch --file ~/.openclaw/backups/memory-core-entry-YYYYMMDDTHHMMSS.json
openclaw config set plugins.slots.memory '"memory-core"' --strict-json
openclaw config validate
```

Only switch `plugins.slots.memory` back to `memory-core` if the user explicitly wants to stop using LanceDB.
