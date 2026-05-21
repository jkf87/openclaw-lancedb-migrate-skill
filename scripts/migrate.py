#!/usr/bin/env python3
"""Run OpenClaw memory-core SQLite -> memory-lancedb migration via the CLI."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path


def run(args: list[str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(args, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)


def strip_to_json(output: str) -> str | None:
    start = output.find("{")
    end = output.rfind("}")
    if start == -1 or end == -1 or end < start:
        return None
    return output[start : end + 1]


def print_command(args: list[str]) -> None:
    print("+ " + " ".join(args), file=sys.stderr)


def read_memory_lancedb_config(openclaw: str) -> dict:
    cmd = [openclaw, "config", "get", "plugins.entries.memory-lancedb", "--json"]
    print_command(cmd)
    result = run(cmd)
    print(result.stdout, file=sys.stderr)
    if result.returncode != 0:
        raise RuntimeError("Could not read plugins.entries.memory-lancedb config")
    payload = strip_to_json(result.stdout)
    if not payload:
        raise RuntimeError("OpenClaw did not return JSON for memory-lancedb config")
    return json.loads(payload)


def read_memory_core_entry(openclaw: str) -> dict | None:
    cmd = [openclaw, "config", "get", "plugins.entries.memory-core", "--json"]
    print_command(cmd)
    result = run(cmd)
    print(result.stdout, file=sys.stderr)
    if result.returncode != 0:
        return None
    payload = strip_to_json(result.stdout)
    return json.loads(payload) if payload else None


def rebuild_lancedb_dir(openclaw: str) -> Path:
    entry = read_memory_lancedb_config(openclaw)
    db_path = entry.get("config", {}).get("dbPath")
    if not isinstance(db_path, str) or not db_path:
        raise RuntimeError("plugins.entries.memory-lancedb.config.dbPath is missing")
    path = Path(db_path).expanduser()
    if not path.exists():
        print(f"LanceDB path does not exist yet, nothing to back up: {path}", file=sys.stderr)
        return path
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    backup = path.with_name(f"{path.name}-backup-{stamp}")
    shutil.move(str(path), str(backup))
    print(f"Moved existing LanceDB directory to backup: {backup}", file=sys.stderr)
    return path


def cleanup_memory_core_warning(openclaw: str) -> Path | None:
    entry = read_memory_core_entry(openclaw)
    if entry is None:
        print("memory-core config entry is already absent; no warning cleanup needed", file=sys.stderr)
        return None
    backup_dir = Path.home() / ".openclaw" / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%dT%H%M%S")
    backup = backup_dir / f"memory-core-entry-{stamp}.json"
    backup.write_text(
        json.dumps({"plugins": {"entries": {"memory-core": entry}}}, ensure_ascii=False, indent=2)
        + "\n",
        encoding="utf-8",
    )
    print(f"Backed up memory-core config entry to: {backup}", file=sys.stderr)
    unset_cmd = [openclaw, "config", "unset", "plugins.entries.memory-core"]
    print_command(unset_cmd)
    unset_result = run(unset_cmd)
    print(unset_result.stdout, file=sys.stderr)
    if unset_result.returncode != 0:
        raise RuntimeError("Could not unset plugins.entries.memory-core")
    return backup


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Migrate OpenClaw memory-core SQLite chunks into memory-lancedb."
    )
    parser.add_argument("--openclaw", default="openclaw", help="OpenClaw executable path")
    parser.add_argument("--db", help="Import one memory-core SQLite database")
    parser.add_argument("--all", action="store_true", help="Import all SQLite files")
    parser.add_argument("--limit", type=int, help="Maximum chunks per SQLite database")
    parser.add_argument("--batch-size", type=int, default=1000, help="Import batch size")
    parser.add_argument(
        "--rebuild-lancedb",
        action="store_true",
        help="Move the current LanceDB directory aside before applying the import",
    )
    parser.add_argument(
        "--cleanup-memory-core-warning",
        action="store_true",
        help="Back up and unset plugins.entries.memory-core after a successful apply",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="Preview without writing")
    mode.add_argument("--apply", action="store_true", help="Write to LanceDB")
    args = parser.parse_args()

    openclaw = shutil.which(args.openclaw) or args.openclaw
    if not Path(openclaw).exists() and shutil.which(openclaw) is None:
        print(f"OpenClaw executable not found: {args.openclaw}", file=sys.stderr)
        return 127

    help_cmd = [openclaw, "ltm", "--help"]
    print_command(help_cmd)
    help_result = run(help_cmd)
    print(help_result.stdout, file=sys.stderr)
    if help_result.returncode != 0:
        return help_result.returncode
    if "import-memory-core" not in help_result.stdout:
        print(
            "OpenClaw memory-lancedb is active, but `ltm import-memory-core` is missing. "
            "Update or patch @openclaw/memory-lancedb first.",
            file=sys.stderr,
        )
        return 2
    if args.rebuild_lancedb and not args.apply:
        print("--rebuild-lancedb requires --apply", file=sys.stderr)
        return 2
    if args.rebuild_lancedb:
        try:
            rebuild_lancedb_dir(openclaw)
        except RuntimeError as error:
            print(str(error), file=sys.stderr)
            return 2

    import_cmd = [openclaw, "ltm", "import-memory-core"]
    if args.db:
        import_cmd.extend(["--db", args.db])
    else:
        import_cmd.append("--all")
    if args.limit is not None:
        import_cmd.extend(["--limit", str(args.limit)])
    if args.batch_size:
        import_cmd.extend(["--batch-size", str(args.batch_size)])
    if not args.apply:
        import_cmd.append("--dry-run")

    print_command(import_cmd)
    result = run(import_cmd)
    print(result.stdout)
    if result.returncode != 0:
        return result.returncode

    payload = strip_to_json(result.stdout)
    if payload:
        parsed = json.loads(payload)
        planned = sum(item.get("planned", 0) for item in parsed.get("results", []))
        imported = sum(item.get("imported", 0) for item in parsed.get("results", []))
        skipped = sum(item.get("skipped", 0) for item in parsed.get("results", []))
        mode_name = "apply" if args.apply else "dry-run"
        print(f"{mode_name}: planned={planned} imported={imported} skipped={skipped}", file=sys.stderr)

    if args.cleanup_memory_core_warning:
        if not args.apply:
            print("--cleanup-memory-core-warning requires --apply", file=sys.stderr)
            return 2
        try:
            cleanup_memory_core_warning(openclaw)
        except RuntimeError as error:
            print(str(error), file=sys.stderr)
            return 2

    stats_cmd = [openclaw, "ltm", "stats"]
    print_command(stats_cmd)
    stats_result = run(stats_cmd)
    print(stats_result.stdout, file=sys.stderr)
    return stats_result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
