from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any, cast

import pytest
from google.cloud import bigquery
from launch_atlas import cloud_pipeline
from launch_atlas.config import Settings
from launch_atlas.pipeline import import_raw, rebuild_state
from launch_atlas.storage.exports import export_current
from launch_atlas.storage.local import atomic_json, digest, read_json
from launch_atlas.storage.state import StateStore
from launch_atlas.warehouse import guards
from launch_atlas.warehouse.loading import CloudTarget
from launch_atlas.warehouse.worker_checkpoint import BigQueryWorkerState, checkpoint, restore
from launch_atlas.windows import create_backfill_plan
from launch_atlas.worker import initialize_worker

TARGET = CloudTarget("test-project", "space_launch_atlas", "europe-west1")
PRODUCTION = "sla-input-v1-production"
NEXT_WEEK = "2026-12-13T17:01:00+00:00"


def soon(seconds: float) -> str:
    return (datetime.now(UTC) + timedelta(seconds=seconds)).isoformat()


def snapshot_document(file_hash: str) -> dict[str, Any]:
    return {
        "export": {"files": {"launch.parquet": {"sha256": file_hash, "rows": 1}}},
        "transformations": {"code_revision": {"source_files_sha256": "code"}},
    }


class FakeState:
    """In-memory stand-in with the same ownership rules as the hosted control row."""

    def __init__(self, bundle: bytes) -> None:
        self.bundles = {digest(bundle): bundle}
        self.row: dict[str, Any] = {
            "generation": digest(bundle),
            "owner": None,
            "active_slot": None,
            "completed_slot": -1,
        }
        self.calls: list[str] = []

    def control_row(self) -> dict[str, Any]:
        return dict(self.row)

    def claim(self, owner: str, slot: int) -> str | None:
        if self.row["owner"] is not None:
            return None
        self.row.update(owner=owner, active_slot=slot)
        return self.row["generation"]

    def read(self, generation: str) -> bytes:
        return self.bundles[generation]

    def _store(self, bundle: bytes) -> None:
        self.bundles[digest(bundle)] = bundle
        self.row["generation"] = digest(bundle)

    def save_progress(self, owner: str, slot: int, bundle: bytes) -> bool:
        assert self.row["owner"] == owner
        self.calls.append("save_progress")
        self._store(bundle)
        return True

    def commit(self, owner: str, slot: int, bundle: bytes, *, completed: bool) -> bool:
        assert self.row["owner"] == owner
        self.calls.append(f"commit:{completed}")
        self._store(bundle)
        self.row.update(owner=None, active_slot=None)
        if completed:
            self.row["completed_slot"] = slot
        return True

    def release(self, owner: str, slot: int) -> bool:
        assert self.row["owner"] == owner
        self.calls.append("release")
        self.row.update(owner=None, active_slot=None)
        return True

    def prune(self, keep: set[str]) -> int:
        stale = set(self.bundles) - keep
        for generation in stale:
            del self.bundles[generation]
        return len(stale)

    def worker(self, tmp_path: Path) -> dict[str, Any]:
        folder = tmp_path / f"inspect-{len(list(tmp_path.glob('inspect-*')))}"
        restore(self.bundles[self.row["generation"]], self.row["generation"], folder)
        return read_json(folder / "worker" / "state.json")


class Harness:
    def __init__(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        self.tmp_path = tmp_path
        original = tmp_path / "original"
        settings = Settings(data_dir=original)
        create_backfill_plan(
            StateStore(original), settings, "history", 1957, 1957, frozen_as_of=datetime.now(UTC)
        )
        initialize_worker(settings, "history")
        atomic_json(original / "snapshots" / f"{PRODUCTION}.json", snapshot_document("old"))
        self.state = FakeState(checkpoint(original))
        self.runs = 0
        self.published: list[str] = []
        self.release_reads = 0
        self.ticks: list[dict[str, Any]] = [
            {"status": "waiting_weekly", "next_action_at_utc": NEXT_WEEK}
        ]
        self.tick_calls = 0
        self.sleeps: list[float] = []
        self.queried = 0
        self.outcome: dict[str, Any] | Exception = {"status": "published", "release_id": "new"}

        monkeypatch.setattr(cloud_pipeline, "BigQueryRawResponseArchive", lambda *args: object())
        monkeypatch.setattr(cloud_pipeline, "tick_worker", self.tick)
        monkeypatch.setattr(cloud_pipeline, "BigQueryReportingStore", self.reporting)
        monkeypatch.setattr(
            cloud_pipeline, "create_input_snapshot", lambda settings: snapshot_document("new")
        )
        monkeypatch.setattr(guards, "monthly_query_usage", lambda *args: (self.queried, 1))
        monkeypatch.setattr(guards, "project_storage_usage", lambda *args: (0, 1))

    def tick(self, settings: Settings, *, max_requests: int, raw_archive: object) -> dict[str, Any]:
        assert max_requests == 8
        path = settings.data_dir / "worker" / "state.json"
        worker = read_json(path)
        self.tick_calls += 1
        worker["heartbeat_at_utc"] = f"heartbeat-{self.runs}"
        if self.ticks:
            worker.update(self.ticks.pop(0), requests_total=worker["requests_total"] + 1)
        atomic_json(path, worker)
        return worker

    def reporting(self, *args: object, **kwargs: object) -> Any:
        self.release_reads += 1
        manifest = SimpleNamespace(release_id="current", input_snapshot_id=PRODUCTION)
        return SimpleNamespace(active_release_manifest=lambda: manifest)

    def publisher(self, *args: Any) -> dict[str, Any]:
        self.published.append(args[-1])
        if isinstance(self.outcome, Exception):
            raise self.outcome
        return self.outcome

    def run(self, *, publish: bool = True, scope_confirmed: bool = True) -> dict[str, Any]:
        self.runs += 1
        return cloud_pipeline.run_pipeline(
            cast(bigquery.Client, object()),
            cast(BigQueryWorkerState, self.state),
            target=TARGET,
            data_dir=self.tmp_path / f"container-{self.runs}",
            publish=publish,
            scope_confirmed=scope_confirmed,
            publisher=self.publisher,
            sleep=self.sleeps.append,
            clock=lambda: sum(self.sleeps),
        )


@pytest.fixture
def harness(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Harness:
    return Harness(tmp_path, monkeypatch)


def test_changed_inputs_are_saved_before_publication_then_published_once(
    harness: Harness,
) -> None:
    first = harness.run()

    assert first["publication"] == {"status": "published", "release_id": "new"}
    assert harness.published == ["current"]
    assert harness.state.calls == ["save_progress", "commit:True"]
    assert len(harness.state.bundles) == 2

    second = harness.run()

    assert second["publication"] == {"status": "up_to_date"}
    assert harness.published == ["current"]
    assert harness.release_reads == 1
    assert harness.state.calls[2:] == ["release"]


def test_unfinished_collection_is_saved_without_touching_the_warehouse(harness: Harness) -> None:
    harness.ticks = [{"status": "waiting_quota", "next_action_at_utc": soon(7200)}]

    result = harness.run()

    assert result["publication"] == {"status": "collection_not_complete"}
    assert cloud_pipeline.exit_code(result) == 1
    assert harness.state.calls == ["commit:False"]
    assert harness.release_reads == 0


def test_a_throttled_refresh_finishes_inside_one_weekly_run(harness: Harness) -> None:
    harness.ticks = [
        {"status": "ready", "next_action_at_utc": soon(5)},
        {"status": "waiting_quota", "next_action_at_utc": soon(600)},
        {"status": "waiting_weekly", "next_action_at_utc": NEXT_WEEK},
    ]

    result = harness.run()

    assert harness.tick_calls == 3
    assert [round(wait, -1) for wait in harness.sleeps] == [0, 600]
    assert result["publication"] == {"status": "published", "release_id": "new"}
    assert cloud_pipeline.exit_code(result) == 0


def test_a_wait_beyond_the_time_budget_ends_the_run_for_a_person_to_see(
    harness: Harness,
) -> None:
    harness.ticks = [{"status": "waiting_quota", "next_action_at_utc": soon(3000)}]

    result = harness.run()

    assert harness.tick_calls == 1 and harness.sleeps == []
    assert result["worker_status"] == "waiting_quota"
    assert harness.state.calls == ["commit:False"]
    assert cloud_pipeline.exit_code(result) == 1


def test_ticks_per_run_are_capped(harness: Harness) -> None:
    harness.ticks = [{"status": "ready", "next_action_at_utc": soon(0)}] * 10

    harness.run()

    assert harness.tick_calls == cloud_pipeline.MAX_TICKS


def test_the_next_refresh_is_due_early_so_a_weekly_schedule_cannot_miss_it(
    harness: Harness, tmp_path: Path
) -> None:
    harness.run()

    assert harness.state.worker(tmp_path)["next_action_at_utc"] == "2026-12-13T05:01:00+00:00"


def test_candidate_only_mode_builds_once_and_publishes_after_it_is_enabled(
    harness: Harness,
) -> None:
    harness.outcome = {"status": "candidate_built", "candidate_validation_passed": True}
    assert harness.run(publish=False)["publication"] == {"status": "candidate_built"}
    assert harness.run(publish=False)["publication"] == {"status": "up_to_date"}
    assert len(harness.published) == 1

    harness.outcome = {"status": "published", "release_id": "new"}
    assert harness.run()["publication"]["status"] == "published"
    assert len(harness.published) == 2


def test_failed_publication_keeps_collected_data_and_is_not_repeated(
    harness: Harness, tmp_path: Path
) -> None:
    harness.outcome = RuntimeError("volume drift")

    assert harness.run()["publication"] == {"status": "failed", "error_type": "RuntimeError"}
    assert harness.state.worker(tmp_path)["requests_total"] == 1

    assert harness.run()["publication"] == {"status": "held_after_failure"}
    assert len(harness.published) == 1


@pytest.mark.parametrize("scope_confirmed", [True, False])
def test_publication_waits_when_the_free_allowance_is_not_assured(
    harness: Harness, scope_confirmed: bool
) -> None:
    harness.queried = guards.FREE_QUERY_BYTES if scope_confirmed else 0

    result = harness.run(scope_confirmed=scope_confirmed)

    assert result["publication"]["status"] == "deferred"
    assert harness.published == []


def test_a_blocked_worker_is_saved_and_the_error_is_raised(
    harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    def blocked(settings: Settings, **kwargs: object) -> dict[str, Any]:
        raise ValueError("source failure")

    monkeypatch.setattr(cloud_pipeline, "tick_worker", blocked)

    with pytest.raises(ValueError, match="source failure"):
        harness.run()

    assert harness.state.calls == ["commit:False"]
    assert harness.published == []


def test_a_failing_release_check_keeps_the_data_and_frees_the_state(
    harness: Harness, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    def unavailable(*args: object, **kwargs: object) -> Any:
        raise ConnectionError("BigQuery unavailable")

    monkeypatch.setattr(cloud_pipeline, "BigQueryReportingStore", unavailable)

    result = harness.run()

    assert result["publication"] == {"status": "deferred", "reason": "ConnectionError"}
    assert harness.state.row["owner"] is None
    assert harness.state.worker(tmp_path)["requests_total"] == 1
    assert cloud_pipeline.exit_code(result) == 1


def test_inputs_are_remembered_as_saved_after_the_build_exports_again(
    harness: Harness, monkeypatch: pytest.MonkeyPatch
) -> None:
    exported = ["new"]
    monkeypatch.setattr(
        cloud_pipeline, "create_input_snapshot", lambda settings: snapshot_document(exported[0])
    )
    build = harness.publisher

    def builds_after_exporting(*args: Any) -> dict[str, Any]:
        exported[0] = "new-after-export"
        return build(*args)

    monkeypatch.setattr(harness, "publisher", builds_after_exporting)
    harness.outcome = {"status": "candidate_built", "candidate_validation_passed": True}
    harness.run(publish=False)

    assert harness.run(publish=False)["publication"] == {"status": "up_to_date"}
    assert len(harness.published) == 1


@pytest.mark.parametrize(
    ("result", "code"),
    [
        ({"worker_status": "blocked", "publication": {"status": "collection_not_complete"}}, 1),
        ({"worker_status": "waiting_quota", "publication": {"status": "up_to_date"}}, 1),
        ({"worker_status": "waiting_weekly", "publication": {"status": "up_to_date"}}, 0),
        ({"worker_status": "waiting_weekly", "publication": {"status": "held_after_failure"}}, 1),
        ({"generation": "abc"}, 0),
    ],
)
def test_only_runs_that_need_a_person_fail(result: dict[str, Any], code: int) -> None:
    assert cloud_pipeline.exit_code(result) == code


def test_a_restore_failure_releases_ownership_before_any_source_request(
    harness: Harness,
) -> None:
    harness.state.bundles = {key: b"damaged" for key in harness.state.bundles}

    with pytest.raises(ValueError, match="SHA-256"):
        harness.run()

    assert harness.state.calls == ["release"]
    assert harness.tick_calls == 0


def test_an_owned_state_is_never_taken_over(harness: Harness) -> None:
    harness.state.row["owner"] = "dead-run"

    with pytest.raises(RuntimeError, match="did not finish"):
        harness.run()

    assert harness.state.calls == []


def test_resume_clears_a_held_publication(harness: Harness, tmp_path: Path) -> None:
    harness.outcome = RuntimeError("volume drift")
    harness.run()

    cloud_pipeline.resume(
        cast(BigQueryWorkerState, harness.state),
        tmp_path / "resume",
        "reviewed the row counts",
    )

    harness.outcome = {"status": "published", "release_id": "new"}
    worker = harness.state.worker(tmp_path)
    assert "publication" not in worker and worker["status"] == "ready"


class FakeBigQuery:
    project = "test-project"

    def __init__(self) -> None:
        self.tables: dict[str, list[dict[str, Any]]] = {}

    def create_table(self, table: bigquery.Table, **kwargs: Any) -> None:
        name = f"{table.project}.{table.dataset_id}.{table.table_id}"
        if name in self.tables and not kwargs.get("exists_ok"):
            raise ValueError("table already exists")
        self.tables.setdefault(name, [])

    def load_table_from_json(
        self, rows: list[dict[str, Any]], table: str, **kwargs: Any
    ) -> SimpleNamespace:
        config = kwargs["job_config"]
        truncate = config.write_disposition == "WRITE_TRUNCATE"
        self.tables[table] = list(rows) if truncate else self.tables[table] + list(rows)
        return SimpleNamespace(result=lambda timeout: None, output_rows=len(rows))

    def list_rows(self, table: str, **kwargs: Any) -> list[dict[str, Any]]:
        import base64

        return [
            {**row, "body": base64.b64decode(row["body"])}
            if "body" in row
            else {"owner": None} | row
            for row in self.tables[table]
        ]

    def list_tables(self, dataset: str, **kwargs: Any) -> list[SimpleNamespace]:
        return [
            SimpleNamespace(table_id=name.rsplit(".", 1)[1])
            for name in self.tables
            if name.startswith(dataset + ".")
        ]

    def delete_table(self, table: str, **kwargs: Any) -> None:
        self.tables.pop(table, None)


def test_hosted_state_round_trips_bundles_and_prunes_old_ones() -> None:
    client = FakeBigQuery()
    state = BigQueryWorkerState(
        cast(bigquery.Client, client), "europe-west1", "space_launch_atlas_state"
    )
    first, second, third = b"a" * 5_000_000, b"b" * 10, b"c" * 10

    generation = state.initialize(first)
    assert state.read(generation) == first
    assert state.control_row()["completed_slot"] == -1
    with pytest.raises(ValueError, match="already exists"):
        state.initialize(second)
    assert state.read(generation) == first

    assert state._save(second) == state._save(second)
    assert state.read(digest(second)) == second
    state._save(third)

    assert state.prune({digest(third), digest(second)}) == 1
    assert sorted(item.table_id for item in client.list_tables(state.dataset)) == sorted(
        [
            "worker_control",
            "worker_bundle_" + digest(second),
            "worker_bundle_" + digest(third),
        ]
    )


def test_seeding_refuses_data_that_lost_its_raw_manifests(tmp_path: Path) -> None:
    source, accepted = tmp_path / "raw-source", tmp_path / "accepted"
    fixture = Path(__file__).parent / "fixtures" / "ll2_public_sample.json"
    import_raw(Settings(data_dir=source), fixture, "fixture-import", "2026-11-01T16:52:44Z")
    rebuild_state(Settings(data_dir=source), accepted, include_run_ids={"fixture-import"})
    StateStore(accepted).set_latest_refresh_asof("2026-11-01T12:00:00Z")
    export_current(Settings(data_dir=accepted))

    cloud_pipeline.verify_seed_source(accepted)

    (accepted / "raw" / "ll2" / "fixture-import" / "manifest.json").unlink()
    with pytest.raises(ValueError, match="has no raw manifest"):
        cloud_pipeline.verify_seed_source(accepted)


def test_a_failed_run_names_a_validation_reason_but_never_other_error_text(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("GCP_PROJECT_ID", "test-project")
    monkeypatch.setenv("GCP_LOCATION", "europe-west1")

    def client_that_fails(error: Exception) -> Any:
        def build(*args: object, **kwargs: object) -> Any:
            raise error

        return build

    monkeypatch.setattr(
        cloud_pipeline.bigquery,
        "Client",
        client_that_fails(ValueError("Accepted acquisition a1 has no raw manifest")),
    )
    assert cloud_pipeline.main(["status"]) == 1
    assert json.loads(capsys.readouterr().err) == {
        "status": "failed",
        "error_type": "ValueError",
        "reason": "Accepted acquisition a1 has no raw manifest",
    }

    monkeypatch.setattr(
        cloud_pipeline.bigquery,
        "Client",
        client_that_fails(ConnectionError("https://example.invalid/?token=secret")),
    )
    assert cloud_pipeline.main(["status"]) == 1
    assert json.loads(capsys.readouterr().err) == {
        "status": "failed",
        "error_type": "ConnectionError",
    }


def test_missing_cloud_settings_stop_before_any_client_is_built(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("GCP_PROJECT_ID", raising=False)
    monkeypatch.delenv("GCP_LOCATION", raising=False)

    assert cloud_pipeline.main([]) == 2
