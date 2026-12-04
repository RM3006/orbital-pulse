"""Back up the local pipeline data into data/backups and verify every copied file.

The source is only read. The database is copied with SQLite's backup call, which gives a
consistent copy even if a write-ahead log exists. Replay audit copies and lock files are
left out: they can be rebuilt from what is kept.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import sys
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

DATABASE = "state/launch_atlas.sqlite"


def long(path: Path) -> Path:
    """Windows limits ordinary paths to 260 characters; this prefix lifts the limit."""
    return Path("\\\\?\\" + str(path.resolve())) if os.name == "nt" else path


def sha256(path: Path) -> str:
    with long(path).open("rb") as handle:
        return hashlib.file_digest(handle, "sha256").hexdigest()


def wanted(data_dir: Path, path: Path) -> bool:
    relative = path.relative_to(data_dir)
    return not (
        relative.parts[0] in ("backups", "state")
        or any(part.startswith("audit-") for part in relative.parts[:-1])
        or path.suffix == ".lock"
    )


def readonly(path: Path) -> sqlite3.Connection:
    return sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True)


def table_counts(connection: sqlite3.Connection) -> dict[str, int]:
    names = [
        row[0]
        for row in connection.execute(
            "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'"
        )
    ]
    return {
        name: connection.execute(f'SELECT COUNT(*) FROM "{name}"').fetchone()[0]
        for name in sorted(names)
    }


def backup(data_dir: Path, name: str) -> dict[str, Any]:
    data_dir = data_dir.resolve()
    destination = data_dir / "backups" / name
    if destination.exists():
        raise ValueError(f"{destination} already exists; choose another name")
    if not (data_dir / DATABASE).is_file():
        raise ValueError("There is no state database to back up")
    sources = [p for p in sorted(long(data_dir).rglob("*")) if p.is_file()]
    sources = [data_dir / p.relative_to(long(data_dir)) for p in sources]
    sources = [p for p in sources if wanted(data_dir, p)]
    needed = sum(long(p).stat().st_size for p in sources) + (data_dir / DATABASE).stat().st_size
    if shutil.disk_usage(data_dir).free < needed * 2:
        raise ValueError("Not enough free disk space for the backup")

    for source in sources:
        target = destination / source.relative_to(data_dir)
        long(target.parent).mkdir(parents=True, exist_ok=True)
        shutil.copy2(long(source), long(target))
    (destination / "state").mkdir(parents=True, exist_ok=True)
    with closing(readonly(data_dir / DATABASE)) as live:
        with closing(sqlite3.connect(destination / DATABASE)) as copy:
            live.backup(copy)

    problems: list[str] = []
    files: dict[str, dict[str, Any]] = {}
    for source in sources:
        relative = source.relative_to(data_dir).as_posix()
        copied = destination / relative
        if not long(copied).is_file():
            problems.append(f"missing from the copy: {relative}")
            continue
        digest = sha256(copied)
        files[relative] = {"sha256": digest, "bytes": long(copied).stat().st_size}
        if digest != sha256(source):
            problems.append(f"differs from the source: {relative}")
    with (
        closing(readonly(data_dir / DATABASE)) as live,
        closing(readonly(destination / DATABASE)) as copy,
    ):
        if (integrity := copy.execute("PRAGMA integrity_check").fetchone()[0]) != "ok":
            problems.append(f"database integrity check: {integrity}")
        if (counts := table_counts(copy)) != table_counts(live):
            problems.append("database row counts differ from the source")
        schema = copy.execute("PRAGMA user_version").fetchone()[0]
    files[DATABASE] = {
        "sha256": sha256(destination / DATABASE),
        "bytes": (destination / DATABASE).stat().st_size,
    }
    summary = {
        "created_utc": datetime.now(UTC).isoformat(),
        "files": len(files),
        "schema_version": schema,
        "table_rows": counts,
        "problems": problems,
    }
    (destination / "MANIFEST.json").write_text(
        json.dumps({**summary, "file_hashes": files}, indent=1), encoding="utf-8"
    )
    return {**summary, "backup": str(destination)}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=Path("data"))
    parser.add_argument("--name", default=datetime.now().strftime("%Y-%m-%d-%H%M%S"))
    arguments = parser.parse_args(argv)
    try:
        result = backup(arguments.data_dir, arguments.name)
    except ValueError as error:
        print(json.dumps({"status": "failed", "reason": str(error)}), file=sys.stderr)
        return 1
    print(json.dumps({**result, "table_rows": result["table_rows"]}, indent=1))
    return 1 if result["problems"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
