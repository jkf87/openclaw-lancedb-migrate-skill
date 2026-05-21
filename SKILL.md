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
7. Verify with `openclaw ltm stats` and, if useful, `openclaw ltm list --limit 5 --order-by-created-at`.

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

The script delegates writes to `openclaw ltm import-memory-core`; it does not implement a separate LanceDB writer. This keeps schema behavior owned by the OpenClaw plugin.

## Validation

A successful migration has all of these:

- `openclaw ltm --help` lists `import-memory-core`.
- Dry-run JSON reports expected `planned` counts.
- Apply JSON reports `imported == planned` for valid files.
- `openclaw ltm stats` reports a nonzero `Total memories`.

If a file has `skipped > 0`, inspect whether its `chunks.embedding` values are malformed or have a different vector dimension than the active memory-lancedb embedding configuration.
