import sqlite3
from contextlib import closing
from copy import deepcopy
from pathlib import Path
from typing import Any

import pytest
from launch_atlas.storage.state import StateStore


def acquisition(
    store: StateStore,
    acquisition_id: str,
    records: list[dict[str, Any]],
    observed_at: str,
) -> dict[str, Any]:
    payload = [
        (record, {"artifact": f"fixture-{acquisition_id}.json", "observed_at_utc": observed_at})
        for record in records
    ]
    return store.apply_acquisition(acquisition_id, acquisition_id, payload)


def test_cross_run_transitions_keep_a_b_a_and_replay_is_idempotent(
    tmp_path: Path, records: list[dict[str, Any]]
) -> None:
    store = StateStore(tmp_path)
    first = deepcopy(records[2])
    changed = deepcopy(first)
    changed["status"] = {"id": 7, "name": "Partial Failure"}
    changed["last_updated"] = "2026-11-02T12:00:00Z"
    returned = deepcopy(first)
    returned["last_updated"] = "2026-11-03T12:00:00Z"

    assert acquisition(store, "a1", [first], "2026-11-01T17:00:00Z")["new"] == 1
    assert acquisition(store, "a1", [first], "2026-11-01T17:00:00Z")["already_applied"]
    assert acquisition(store, "a2", [changed], "2026-11-02T17:00:00Z")["changed"] == 1
    assert acquisition(store, "a3", [returned], "2026-11-03T17:00:00Z")["changed"] == 1
    assert store.summary() == {
        "acquisition": 3,
        "launch_current": 1,
        "record_sighting": 3,
        "observation_event": 3,
        "state_conflict": 0,
        "raw_request": 0,
    }


def test_observation_event_keys_survive_state_rebuild(
    tmp_path: Path, records: list[dict[str, Any]]
) -> None:
    first_state = StateStore(tmp_path / "event-keys-original")
    rebuilt_state = StateStore(tmp_path / "event-keys-rebuilt")
    original = deepcopy(records[2])
    changed = deepcopy(original)
    changed["status"] = {"id": 7, "name": "Partial Failure"}
    changed["last_updated"] = "2026-11-02T12:00:00Z"
    returned = deepcopy(original)
    returned["last_updated"] = "2026-11-03T12:00:00Z"
    acquisitions = (("a1", original), ("a2", changed), ("a3", returned))

    for store in (first_state, rebuilt_state):
        for acquisition_id, record in acquisitions:
            acquisition(store, acquisition_id, [record], "2026-11-01T17:00:00Z")

    first = first_state.observation_records()
    rebuilt = rebuilt_state.observation_records()
    keys = [event["observation_event_key"] for event in first]
    assert len(keys) == 3
    assert len(set(keys)) == 3
    assert keys == [event["observation_event_key"] for event in rebuilt]
    assert all(event["record_ordinal"] == 0 for event in first)
    assert {event["semantic_hash_version"] for event in first} == {"2"}


def test_stale_and_equal_timestamp_conflict_do_not_replace_current(
    tmp_path: Path, records: list[dict[str, Any]]
) -> None:
    store = StateStore(tmp_path)
    newest = deepcopy(records[2])
    newest["last_updated"] = "2026-11-03T12:00:00Z"
    acquisition(store, "newest", [newest], "2026-11-03T17:00:00Z")
    stale = deepcopy(newest)
    stale["status"] = {"id": 4, "name": "Failure"}
    stale["last_updated"] = "2026-11-02T12:00:00Z"
    assert acquisition(store, "stale", [stale], "2026-11-04T17:00:00Z")["stale"] == 1
    tied = deepcopy(newest)
    tied["status"] = {"id": 7, "name": "Partial Failure"}
    assert acquisition(store, "tied", [tied], "2026-11-05T17:00:00Z")["conflict"] == 1

    [(current, _)] = store.current_records()
    assert (current["status"]["id"], current["status"]["name"]) == (3, "Launch Successful")
    with store.session() as connection:
        assert connection.execute("SELECT COUNT(*) FROM observation_event").fetchone()[0] == 1


def test_record_text_is_kept_once_and_compressed(
    tmp_path: Path, records: list[dict[str, Any]]
) -> None:
    store = StateStore(tmp_path)
    first = deepcopy(records[2])
    changed = deepcopy(first)
    changed["status"] = {"id": 7, "name": "Partial Failure"}
    changed["last_updated"] = "2026-11-02T12:00:00Z"
    returned = deepcopy(first)
    returned["last_updated"] = "2026-11-03T12:00:00Z"
    acquisition(store, "a1", [first], "2026-11-01T17:00:00Z")
    acquisition(store, "a2", [changed], "2026-11-02T17:00:00Z")
    acquisition(store, "a3", [returned], "2026-11-03T17:00:00Z")
    acquisition(store, "a4", [returned], "2026-11-04T17:00:00Z")
    acquisition(store, "a5", [first], "2026-11-05T17:00:00Z")

    with store.session() as connection:
        kept = {
            row[0]: (row[1], len(row[2]))
            for row in connection.execute(
                "SELECT acquisition_id, disposition, record_zlib FROM record_sighting"
            )
        }
    assert {key: value[0] for key, value in kept.items()} == {
        "a1": "new",
        "a2": "changed",
        "a3": "changed",
        "a4": "unchanged",
        "a5": "stale",
    }
    assert [key for key, value in kept.items() if value[1] == 0] == ["a4", "a5"]
    # The content returned to its first version, and the latest event supplies its text.
    [(current, envelope)] = store.current_records()
    assert current == returned
    assert envelope["observed_at_utc"] == "2026-11-04T17:00:00+00:00"
    assert [event["record_ordinal"] for event in store.observation_records()] == [0, 0, 0]


def version_4_database(root: Path, current_text: str) -> Path:
    """Build the previous layout with the same migrations the store applied before schema 5."""
    path = root / "state" / "launch_atlas.sqlite"
    store = StateStore(root)
    with store.session() as connection:
        connection.executescript(
            """
            DROP INDEX observation_launch;
            ALTER TABLE record_sighting RENAME COLUMN record_zlib TO raw_record_json;
            ALTER TABLE launch_current ADD COLUMN raw_record_json TEXT NOT NULL DEFAULT '';
            PRAGMA user_version = 4;
            """
        )
        connection.execute("INSERT INTO acquisition VALUES ('a1', 't', 'a1', 't')")
        connection.execute("INSERT INTO acquisition VALUES ('a2', 't', 'a2', 't')")
        connection.execute("INSERT INTO semantic_version VALUES ('x', '2', 'h', 't')")
        for acquisition_id, disposition in (("a1", "new"), ("a2", "unchanged")):
            connection.execute(
                "INSERT INTO record_sighting VALUES (?, 0, 'x', '2', 'h', 't', 't', 'raw/p', ?, ?)",
                (acquisition_id, '{"id":"x"}', disposition),
            )
        connection.execute(
            "INSERT INTO observation_event VALUES (1, 'a1', 0, 'x', '2', 'h', 't', 't', 'first')"
        )
        connection.execute(
            "INSERT INTO launch_current (launch_id, hash_version, record_hash, "
            "source_updated_at_utc, first_seen_at_utc, last_seen_at_utc, raw_artifact, "
            "raw_record_json) VALUES ('x', '2', 'h', 't', 't', 't2', 'raw/p', ?)",
            (current_text,),
        )
    return path


def test_version_4_state_migrates_without_losing_current_records(tmp_path: Path) -> None:
    version_4_database(tmp_path, '{"id":"x"}')

    migrated = StateStore(tmp_path)

    assert migrated.current_records() == [
        ({"id": "x"}, {"observed_at_utc": "t2", "artifact": "raw/p"})
    ]
    with migrated.session() as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 5
        lengths = connection.execute(
            "SELECT LENGTH(record_zlib) FROM record_sighting ORDER BY acquisition_id"
        ).fetchall()
    assert lengths[0][0] > 0 and lengths[1][0] == 0


def test_version_4_migration_refuses_to_drop_unrecoverable_text(tmp_path: Path) -> None:
    path = version_4_database(tmp_path, '{"id":"x","edited":true}')

    with pytest.raises(ValueError, match="differ from their latest event"):
        StateStore(tmp_path)

    with closing(sqlite3.connect(path)) as connection:
        assert connection.execute("PRAGMA user_version").fetchone()[0] == 4
        assert connection.execute("SELECT raw_record_json FROM launch_current").fetchone()[0]


def test_failed_acquisition_rolls_back_all_changes(
    tmp_path: Path, records: list[dict[str, Any]]
) -> None:
    store = StateStore(tmp_path)
    valid = deepcopy(records[2])
    invalid = deepcopy(records[3])
    invalid.pop("last_updated")
    with pytest.raises(KeyError):
        acquisition(store, "bad", [valid, invalid], "2026-11-01T17:00:00Z")
    assert store.summary() == {
        "acquisition": 0,
        "launch_current": 0,
        "record_sighting": 0,
        "observation_event": 0,
        "state_conflict": 0,
        "raw_request": 0,
    }


def test_request_evidence_keeps_send_and_receipt_times(
    tmp_path: Path, records: list[dict[str, Any]]
) -> None:
    store = StateStore(tmp_path)
    record = deepcopy(records[2])
    evidence = [
        {
            "url": "https://ll.thespacedevs.com/2.3.0/launches/previous/?limit=1",
            "request_started_at_utc": "2026-11-01T16:59:59Z",
            "observed_at_utc": "2026-11-01T17:00:01Z",
            "http_status": 200,
            "artifact": "raw/fixture.json.gz",
            "sha256": "abc123",
        }
    ]
    store.apply_acquisition(
        "request-run",
        "request-run",
        [(record, {"artifact": "raw/fixture.json.gz", "observed_at_utc": "2026-11-01T17:00:01Z"})],
        request_evidence=evidence,
    )
    with store.session() as connection:
        request = connection.execute("SELECT * FROM raw_request").fetchone()
    assert request["requested_at_utc"] == "2026-11-01T16:59:59+00:00"
    assert request["response_received_at_utc"] == "2026-11-01T17:00:01+00:00"


def test_frozen_window_only_advances_cursor_in_state_commit(
    tmp_path: Path, records: list[dict[str, Any]]
) -> None:
    store = StateStore(tmp_path)
    plan = {
        "parser_version": "2",
        "page_size": 100,
        "start_utc": "2026-01-01T00:00:00Z",
        "end_utc": "2027-01-01T00:00:00Z",
    }
    windows = [
        {
            "window_id": "history-2026-pass-1",
            "stream_id": "history",
            "start_utc": plan["start_utc"],
            "end_utc": plan["end_utc"],
            "query": {"ordering": "net", "include_suborbital": False},
            "initial_url": "https://ll.thespacedevs.com/2.3.0/launches/previous/?offset=0",
        }
    ]
    store.create_plan("history-2026", "backfill", "2026-11-07T00:00:00Z", plan, windows)
    with pytest.raises(ValueError, match="different frozen parameters"):
        store.create_plan(
            "history-2026",
            "backfill",
            "2026-11-07T00:00:00Z",
            {**plan, "page_size": 50},
            [],
        )
    assert store.coverage_cursors() == {}
    store.checkpoint_window("history-2026-pass-1", None)
    store.mark_window_extracted("history-2026-pass-1")
    store.validate_window("history-2026-pass-1", True, 1, 1)
    record = deepcopy(records[2])
    result = store.apply_acquisition(
        "history-2026-page-set",
        "history-2026-page-set",
        [(record, {"artifact": "fixture.json", "observed_at_utc": "2026-11-07T00:01:00Z"})],
        window_id="history-2026-pass-1",
    )
    assert result["new"] == 1
    assert store.window("history-2026-pass-1")["extraction_status"] == "committed"
    assert store.coverage_cursors()["history"] == "2027-01-01T00:00:00+00:00"


def test_split_child_passes_reconcile_against_matching_child(tmp_path: Path) -> None:
    store = StateStore(tmp_path)
    start, end = "2024-01-01T00:00:00+00:00", "2025-01-01T00:00:00+00:00"
    windows = [
        {
            "window_id": f"history-2024-pass-{pass_number}",
            "stream_id": "history",
            "start_utc": start,
            "end_utc": end,
            "pass_number": pass_number,
            "query": {"start": start, "end": end},
            "initial_url": "https://ll.thespacedevs.com/2.3.0/launches/previous/",
        }
        for pass_number in (1, 2)
    ]
    store.create_plan("history", "backfill", "2026-11-07T00:00:00Z", {}, windows)
    children = []
    for month in (1, 2):
        child_start = f"2024-{month:02d}-01T00:00:00+00:00"
        child_end = f"2024-{month + 1:02d}-01T00:00:00+00:00"
        for pass_number in (1, 2):
            children.append(
                {
                    "window_id": f"history-2024-{month:02d}-pass-{pass_number}",
                    "stream_id": "history",
                    "start_utc": child_start,
                    "end_utc": child_end,
                    "pass_number": pass_number,
                    "query": {"start": child_start, "end": child_end},
                    "initial_url": "https://ll.thespacedevs.com/2.3.0/launches/previous/",
                }
            )
    store.split_window("history-2024-pass-1", children)
    with store.session() as connection:
        connection.executemany(
            """UPDATE extraction_window SET extraction_status='committed', content_digest=?
               WHERE window_id=?""",
            [
                ("jan", "history-2024-01-pass-1"),
                ("jan", "history-2024-01-pass-2"),
                ("feb-first", "history-2024-02-pass-1"),
                ("feb-second", "history-2024-02-pass-2"),
            ],
        )

    result = store.reconcile_committed_windows("history")

    assert result == {"checked": 2, "matched": 1, "mismatched": 1, "missing_prior": 0}
    assert [row["window_id"] for row in store.unreconciled_windows("history")] == [
        "history-2024-02-pass-2"
    ]


def test_valid_empty_window_advances_cursor_but_incomplete_window_does_not(tmp_path: Path) -> None:
    store = StateStore(tmp_path)
    windows = [
        {
            "window_id": f"recent-{suffix}",
            "stream_id": "recent",
            "start_utc": f"2026-0{month}-01T00:00:00Z",
            "end_utc": f"2026-0{month + 1}-01T00:00:00Z",
            "query": {"month": month},
            "initial_url": f"https://ll.thespacedevs.com/2.3.0/launches/previous/?offset=0&month={month}",
        }
        for month, suffix in ((1, "jan"), (2, "feb"))
    ]
    store.create_plan("refresh", "refresh", "2026-03-01T00:00:00Z", {}, windows)
    store.checkpoint_window("recent-feb", None)
    store.mark_window_extracted("recent-feb")
    store.validate_window("recent-feb", False, 0, 0)
    with pytest.raises(ValueError, match="validated empty"):
        store.commit_empty_window("recent-feb")
    assert store.coverage_cursors() == {}

    store.checkpoint_window("recent-jan", None)
    store.mark_window_extracted("recent-jan")
    store.validate_window("recent-jan", True, 0, 0)
    store.commit_empty_window("recent-jan")
    assert store.coverage_cursors()["recent"] == "2026-02-01T00:00:00+00:00"
