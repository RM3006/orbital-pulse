from __future__ import annotations

import json
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
from launch_atlas.storage.state import StateStore

from scripts.backup_data import DATABASE, main, sha256


def make_data(root: Path, records: list[dict[str, Any]]) -> Path:
    data = root / "data"
    store = StateStore(data)
    store.apply_acquisition(
        "a1",
        "a1",
        [
            (
                deepcopy(records[2]),
                {"artifact": "raw/p.json.gz", "observed_at_utc": "2026-11-01T17:00:00Z"},
            )
        ],
    )
    files = {
        "worker/state.json": '{"status": "waiting_weekly"}',
        "worker/audit-abc123/state/big.sqlite": "rebuildable replay copy",
        "worker/process.lock": "0",
        "quota.json": '{"requests": []}',
        "raw/ll2/run-1/manifest.json": '{"run_id": "run-1"}',
        "raw/ll2/run-1/response-0001.json.gz": "compressed page",
        "exports/active.json": '{"generation_id": "g1"}',
    }
    for name, body in files.items():
        path = data / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(body, encoding="utf-8")
    return data


def test_backup_copies_what_is_needed_and_proves_it(
    tmp_path: Path, records: list[dict[str, Any]], capsys: pytest.CaptureFixture[str]
) -> None:
    data = make_data(tmp_path, records)
    before = sha256(data / DATABASE)

    assert main(["--data-dir", str(data), "--name", "first"]) == 0

    backup = data / "backups" / "first"
    manifest = json.loads((backup / "MANIFEST.json").read_text(encoding="utf-8"))
    assert manifest["problems"] == []
    assert manifest["table_rows"]["acquisition"] == 1
    assert manifest["table_rows"]["launch_current"] == 1
    assert manifest["schema_version"] == 5
    assert set(manifest["file_hashes"]) == {
        DATABASE,
        "worker/state.json",
        "quota.json",
        "raw/ll2/run-1/manifest.json",
        "raw/ll2/run-1/response-0001.json.gz",
        "exports/active.json",
    }
    # Rebuildable audit copies, locks and earlier backups stay out of the copy.
    assert not (backup / "worker" / "audit-abc123").exists()
    assert not (backup / "worker" / "process.lock").exists()
    assert sha256(data / DATABASE) == before
    assert "first" in capsys.readouterr().out

    assert main(["--data-dir", str(data), "--name", "second"]) == 0
    second = json.loads((data / "backups" / "second" / "MANIFEST.json").read_text("utf-8"))
    assert not any(name.startswith("backups/") for name in second["file_hashes"])


def test_backup_refuses_to_overwrite_and_reports_a_missing_database(
    tmp_path: Path, records: list[dict[str, Any]]
) -> None:
    data = make_data(tmp_path, records)
    assert main(["--data-dir", str(data), "--name", "kept"]) == 0
    marker = data / "backups" / "kept" / "marker.txt"
    marker.write_text("untouched", encoding="utf-8")

    assert main(["--data-dir", str(data), "--name", "kept"]) == 1
    assert marker.read_text(encoding="utf-8") == "untouched"
    assert main(["--data-dir", str(tmp_path / "empty"), "--name", "none"]) == 1
