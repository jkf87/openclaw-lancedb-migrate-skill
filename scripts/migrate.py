#!/usr/bin/env python3
"""Run OpenClaw memory-core SQLite -> memory-lancedb migration via the CLI."""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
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


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Migrate OpenClaw memory-core SQLite chunks into memory-lancedb."
    )
    parser.add_argument("--openclaw", default="openclaw", help="OpenClaw executable path")
    parser.add_argument("--db", help="Import one memory-core SQLite database")
    parser.add_argument("--all", action="store_true", help="Import all SQLite files")
    parser.add_argument("--limit", type=int, help="Maximum chunks per SQLite database")
    parser.add_argument("--batch-size", type=int, default=1000, help="Import batch size")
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

    stats_cmd = [openclaw, "ltm", "stats"]
    print_command(stats_cmd)
    stats_result = run(stats_cmd)
    print(stats_result.stdout, file=sys.stderr)
    return stats_result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
