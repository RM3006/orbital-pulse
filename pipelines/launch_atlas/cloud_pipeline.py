"""Cloud Run entry point: restore state, collect, publish a changed release, save state.

The job runs once a week. One execution repeats worker ticks, each of at most 8 requests
under the shared hourly limit, until the refresh is complete or its time budget ends.
Imports need no credentials.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

from google.cloud import bigquery

from launch_atlas.config import Settings
from launch_atlas.storage.local import atomic_json, digest, read_json
from launch_atlas.storage.snapshots import create_input_snapshot
from launch_atlas.storage.state import StateStore
from launch_atlas.warehouse import guards
from launch_atlas.warehouse.loading import CloudTarget, GoogleBigQuerySourceLoader
from launch_atlas.warehouse.raw_json import BigQueryRawResponseArchive, RawArchiveTarget
from launch_atlas.warehouse.reporting import BigQueryReportingStore
from launch_atlas.warehouse.worker_checkpoint import BigQueryWorkerState, checkpoint, restore
from launch_atlas.worker import resume_worker, tick_worker

MAX_REQUESTS = 8
MAX_BYTES_BILLED_PER_QUERY = 100_000_000
MAX_TICKS = 6
# Waiting for a throttled source is allowed only inside this budget; the job's own timeout
# stays well above it so that the warehouse step still has its time.
COLLECTION_SECONDS = 25 * 60
# A weekly schedule starts within seconds of when the last run began. Making the next
# refresh due a little early means a run is never a minute short and skipped for a week.
EARLY = timedelta(hours=12)

Publisher = Callable[
    [bigquery.Client, Settings, CloudTarget, BigQueryReportingStore, bool, str], dict[str, Any]
]


def publish_with_warehouse_chain(
    client: bigquery.Client,
    settings: Settings,
    target: CloudTarget,
    reporting: BigQueryReportingStore,
    publish: bool,
    expected_active: str,
) -> dict[str, Any]:
    """Run the same dependency chain as `warehouse-run`; any failed step stops it."""
    # Dagster and dbt load only when there is something to build.
    from launch_atlas.warehouse.orchestration import execute_warehouse_pipeline
    from launch_atlas.warehouse.runner import DbtBuilder, WarehousePipeline

    pipeline = WarehousePipeline(
        settings,
        target,
        GoogleBigQuerySourceLoader(client, target.project_id),
        DbtBuilder(target.dataset_prefix + "_scratch"),
        reporting,
        publish=publish,
        expected_active=expected_active,
    )
    execution = execute_warehouse_pipeline(pipeline)
    if not execution.success:
        steps = [event.step_key for event in execution.get_step_failure_events()]
        raise RuntimeError(f"Warehouse chain failed at {steps}")
    return execution.output_for_node("activate_reporting_release")


def update_release(
    client: bigquery.Client,
    settings: Settings,
    target: CloudTarget,
    *,
    publish: bool,
    scope_confirmed: bool,
    publisher: Publisher = publish_with_warehouse_chain,
) -> dict[str, Any]:
    """Build and publish only when the validated inputs differ from what was last handled.

    Each distinct input is built once. A failed build is held for review, because
    repeating it on every schedule would use the monthly query allowance.
    """
    worker_path = settings.data_dir / "worker" / "state.json"
    worker = read_json(worker_path)
    snapshot = create_input_snapshot(settings)
    fingerprint = guards.warehouse_input_fingerprint(snapshot)
    last = worker.get("publication") or {}

    def record(outcome: str, **detail: Any) -> dict[str, Any]:
        # The warehouse chain exports again, so remember the inputs as they are saved.
        handled = guards.warehouse_input_fingerprint(create_input_snapshot(settings))
        worker["publication"] = {"fingerprint": handled, "outcome": outcome, **detail}
        atomic_json(worker_path, worker)
        return {"status": outcome, **detail}

    if last.get("fingerprint") == fingerprint:
        if last["outcome"] == "published":
            return {"status": "up_to_date"}
        if last["outcome"] == "candidate_built" and not publish:
            return {"status": "up_to_date"}
        if last["outcome"] == "failed":
            return {"status": "held_after_failure"}

    reporting = BigQueryReportingStore(
        client,
        target.project_id,
        target.dataset_prefix + "_reporting",
        target.location,
        candidate_dataset=target.dataset_prefix + "_scratch",
        maximum_bytes_billed=MAX_BYTES_BILLED_PER_QUERY,
    )
    active = reporting.active_release_manifest()
    if active is None:
        raise RuntimeError("No validated production release pointer is available")
    production = settings.data_dir / "snapshots" / f"{active.input_snapshot_id}.json"
    if not production.is_file():
        raise RuntimeError("Saved state lacks the production input snapshot")
    if guards.warehouse_input_fingerprint(read_json(production)) == fingerprint:
        return record("published", release_id=active.release_id)

    if not scope_confirmed:
        return {"status": "deferred", "reason": "free-tier scope is not confirmed"}
    queried, _ = guards.monthly_query_usage(client, target.project_id)
    stored, _ = guards.project_storage_usage(client, target.project_id)
    if queried + guards.RUN_QUERY_RESERVE_BYTES > guards.FREE_QUERY_BYTES:
        return {"status": "deferred", "reason": "monthly query allowance reserve"}
    if stored + guards.RUN_STORAGE_RESERVE_BYTES > guards.FREE_STORAGE_BYTES:
        return {"status": "deferred", "reason": "storage allowance reserve"}

    try:
        result = publisher(client, settings, target, reporting, publish, active.release_id)
    except Exception as exc:
        print(json.dumps({"publication_error": type(exc).__name__}), file=sys.stderr)
        return record("failed", error_type=type(exc).__name__)
    if publish:
        if result.get("status") != "published":
            return record("failed", error_type="NotPublished")
        return record("published", release_id=result.get("release_id"))
    if not result.get("candidate_validation_passed"):
        return record("failed", error_type="CandidateRejected")
    return record("candidate_built")


def collect(
    settings: Settings,
    archive: BigQueryRawResponseArchive,
    sleep: Callable[[float], None],
    clock: Callable[[], float],
) -> dict[str, Any]:
    """Tick until the refresh is done, a person is needed, or the time budget would end."""
    started = clock()
    worker = tick_worker(settings, max_requests=MAX_REQUESTS, raw_archive=archive)
    for _ in range(MAX_TICKS - 1):
        if worker["status"] not in ("ready", "waiting_quota"):
            break
        due = datetime.fromisoformat(worker["next_action_at_utc"])
        wait = max(0.0, (due - datetime.now(UTC)).total_seconds())
        if clock() - started + wait > COLLECTION_SECONDS:
            break
        sleep(wait)
        worker = tick_worker(settings, max_requests=MAX_REQUESTS, raw_archive=archive)
    return worker


def run_pipeline(
    client: bigquery.Client,
    state: BigQueryWorkerState,
    *,
    target: CloudTarget,
    data_dir: Path,
    publish: bool,
    scope_confirmed: bool,
    publisher: Publisher = publish_with_warehouse_chain,
    sleep: Callable[[float], None] = time.sleep,
    clock: Callable[[], float] = time.monotonic,
) -> dict[str, Any]:
    """Claim the saved state, collect if due, update the release if needed, and save."""
    row = state.control_row()
    if row["owner"] is not None:
        raise RuntimeError("Hosted state is owned; an earlier run did not finish")
    slot = int(str(row["completed_slot"])) + 1
    owner = uuid4().hex
    previous = state.claim(owner, slot)
    if previous is None:
        raise RuntimeError("Another execution claimed the hosted state")
    try:
        restore(state.read(previous), previous, data_dir)
        settings = Settings.from_env(data_dir=data_dir)
        worker_path = data_dir / "worker" / "state.json"
        before = read_json(worker_path)
        archive = BigQueryRawResponseArchive(
            client, RawArchiveTarget(target.project_id, target.dataset_prefix, target.location)
        )
    except Exception:
        # No source request has been made, so releasing ownership is safe.
        state.release(owner, slot)
        raise

    try:
        worker = collect(settings, archive, sleep, clock)
    except Exception:
        # The worker saved its blocked state and request ledger before raising.
        if not state.commit(owner, slot, checkpoint(data_dir), completed=False):
            raise RuntimeError("Hosted state commit lost its ownership") from None
        raise

    def unchanged(current: dict[str, Any]) -> bool:
        ignored = {"heartbeat_at_utc"}
        return {k: v for k, v in current.items() if k not in ignored} == {
            k: v for k, v in before.items() if k not in ignored
        }

    publication: dict[str, Any] = {"status": "collection_not_complete"}
    saved: str | None = None
    if worker["status"] == "waiting_weekly":
        if not unchanged(worker):
            worker["next_action_at_utc"] = (
                datetime.fromisoformat(worker["next_action_at_utc"]) - EARLY
            ).isoformat()
            atomic_json(worker_path, worker)
            # Keep accepted source data even if the warehouse step stops the container.
            bundle = checkpoint(data_dir)
            if not state.save_progress(owner, slot, bundle):
                raise RuntimeError("Hosted state save lost its ownership")
            saved = digest(bundle)
        try:
            publication = update_release(
                client,
                settings,
                target,
                publish=publish,
                scope_confirmed=scope_confirmed,
                publisher=publisher,
            )
        except Exception as exc:
            # A failed check before any build is retried later; it must not hold the state.
            publication = {"status": "deferred", "reason": type(exc).__name__}

    final = read_json(worker_path)
    if saved is None and unchanged(final):
        if not state.release(owner, slot):
            raise RuntimeError("Hosted state release lost its ownership")
    else:
        bundle = checkpoint(data_dir)
        if not state.commit(owner, slot, bundle, completed=final["status"] == "waiting_weekly"):
            raise RuntimeError("Hosted state commit lost its ownership")
        state.prune({digest(bundle), previous})
    return {
        "worker_status": final["status"],
        "next_action_at_utc": final.get("next_action_at_utc"),
        "requests_total": final.get("requests_total"),
        "publication": publication,
        "publish_enabled": publish,
    }


def verify_seed_source(data_dir: Path) -> None:
    """Refuse to seed from data whose accepted state lacks its raw evidence or export."""
    StateStore(data_dir)  # Apply the current local schema first.
    create_input_snapshot(Settings(data_dir=data_dir))


def exit_code(result: dict[str, Any]) -> int:
    """A run that needs a person must show as a failed execution."""
    publication = (result.get("publication") or {}).get("status")
    held = publication in ("failed", "held_after_failure", "deferred")
    # Only a finished refresh waits for the next week; anything else is unfinished.
    unfinished = result.get("worker_status") not in (None, "waiting_weekly")
    return int(held or unfinished)


def resume(state: BigQueryWorkerState, data_dir: Path, reason: str) -> dict[str, Any]:
    """After a person has investigated, unblock the worker and any held publication."""
    row = state.control_row()
    if row["owner"] is not None:
        raise RuntimeError("Release the owner of the hosted state first")
    slot = int(str(row["completed_slot"])) + 1
    owner = uuid4().hex
    generation = state.claim(owner, slot)
    if generation is None:
        raise RuntimeError("Another execution claimed the hosted state")
    try:
        restore(state.read(generation), generation, data_dir)
        worker = resume_worker(Settings.from_env(data_dir=data_dir), reason)
        if (worker.get("publication") or {}).get("outcome") == "failed":
            del worker["publication"]
            atomic_json(data_dir / "worker" / "state.json", worker)
        bundle = checkpoint(data_dir)
    except Exception:
        state.release(owner, slot)
        raise
    if not state.commit(owner, slot, bundle, completed=False):
        raise RuntimeError("Hosted state commit lost its ownership")
    return {"status": worker["status"]}


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="python -m launch_atlas.cloud_pipeline")
    commands = root.add_subparsers(dest="command")
    commands.add_parser("run", help="The scheduled job (default)")
    commands.add_parser("status", help="Show the saved-state control row")
    seed = commands.add_parser("seed", help="Create hosted state once from local data")
    seed.add_argument("--data-dir", type=Path, default=Path("data"))
    release = commands.add_parser("release-owner", help="Release the owner of a dead run")
    release.add_argument("--owner", required=True)
    resumed = commands.add_parser("resume", help="Unblock after investigation")
    resumed.add_argument("--reason", required=True)
    resumed.add_argument("--data-dir", type=Path, required=True, help="An empty directory")
    return root


def main(argv: list[str] | None = None) -> int:
    arguments = parser().parse_args(argv)
    missing = [name for name in ("GCP_PROJECT_ID", "GCP_LOCATION") if not os.getenv(name)]
    if missing:
        print(json.dumps({"status": "blocked", "missing": missing}), file=sys.stderr)
        return 2
    try:
        target = CloudTarget(
            os.environ["GCP_PROJECT_ID"],
            os.getenv("BIGQUERY_DATASET_PREFIX", "space_launch_atlas"),
            os.environ["GCP_LOCATION"],
        )
        client = bigquery.Client(project=target.project_id, location=target.location)
        state = BigQueryWorkerState(client, target.location, target.dataset_prefix + "_state")
        if arguments.command == "status":
            result: dict[str, Any] = state.control_row()
        elif arguments.command == "seed":
            verify_seed_source(arguments.data_dir)
            result = {"generation": state.initialize(checkpoint(arguments.data_dir))}
        elif arguments.command == "release-owner":
            row = state.control_row()
            if row["owner"] != arguments.owner:
                raise RuntimeError("That owner does not hold the hosted state")
            released = state.release(arguments.owner, int(str(row["active_slot"])))
            result = {"released": released}
        elif arguments.command == "resume":
            result = resume(state, arguments.data_dir, arguments.reason)
        else:
            result = run_pipeline(
                client,
                state,
                target=target,
                data_dir=Path(os.getenv("LOCAL_DATA_DIR", "/tmp/data")),
                publish=os.getenv("PIPELINE_PUBLISH", "false").strip().lower() == "true",
                scope_confirmed=os.getenv("BIGQUERY_FREE_TIER_SCOPE") == "single-project-confirmed",
            )
        print(json.dumps(result, sort_keys=True, default=str), flush=True)
        return exit_code(result)
    except Exception as exc:
        # Cloud Run logs only a safe error type; source URLs/body and credentials stay private.
        # A ValueError carries this project's own validation message, which is safe to show.
        failure = {"status": "failed", "error_type": type(exc).__name__}
        if isinstance(exc, ValueError):
            failure["reason"] = str(exc)[:300]
        print(json.dumps(failure), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
