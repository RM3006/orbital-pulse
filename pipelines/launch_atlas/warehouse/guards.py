"""Checks shared by the scheduled publishers: input equality and free monthly allowances."""

from __future__ import annotations

import hashlib
import json
from datetime import UTC, datetime
from typing import Any

from google.cloud import bigquery

FREE_QUERY_BYTES = 1024**4
FREE_STORAGE_BYTES = 10 * 1024**3
RUN_QUERY_RESERVE_BYTES = 20 * 1024**3
RUN_STORAGE_RESERVE_BYTES = 1024**3


def warehouse_input_fingerprint(snapshot: dict[str, Any]) -> str:
    """Hash warehouse-relevant content, excluding generated IDs and repo commit."""
    export = snapshot.get("export")
    transformations = snapshot.get("transformations")
    if not isinstance(export, dict) or not isinstance(transformations, dict):
        raise ValueError("Input snapshot is missing export or transformation provenance")
    code_revision = transformations.get("code_revision")
    if not isinstance(code_revision, dict):
        raise ValueError("Input snapshot is missing code revision provenance")
    stable_transformations = {
        key: value for key, value in transformations.items() if key != "repository_commit"
    }
    stable_transformations["code_revision"] = {
        key: value for key, value in code_revision.items() if key != "repository_commit"
    }
    identity = {
        "contract_version": snapshot.get("contract_version"),
        "source": snapshot.get("source"),
        "state": snapshot.get("state"),
        "export": {
            key: export.get(key)
            for key in (
                "state_revision",
                "files",
                "rows",
                "coverage",
                "table_contracts",
                "quality_passed",
            )
        },
        "transformations": stable_transformations,
        "source_inputs": snapshot.get("source_inputs"),
    }
    encoded = json.dumps(identity, sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    return hashlib.sha256(encoded.encode("utf-8")).hexdigest()


def monthly_query_usage(client: bigquery.Client, project_id: str) -> tuple[int, int]:
    now = datetime.now(UTC)
    month_start = datetime(now.year, now.month, 1, tzinfo=UTC)
    billed_bytes = 0
    query_jobs = 0
    jobs = client.list_jobs(
        project=project_id,
        all_users=True,
        state_filter="DONE",
        min_creation_time=month_start,
    )
    for job in jobs:
        if str(getattr(job, "job_type", "")).upper() != "QUERY":
            continue
        value = getattr(job, "total_bytes_billed", None)
        if value is None:
            properties = getattr(job, "_properties", {})
            error = (properties.get("status") or {}).get("errorResult") or {}
            reason = error.get("reason")
            processed = getattr(job, "total_bytes_processed", None)
            if processed is None and reason in {
                "accessDenied",
                "invalidQuery",
                "bytesBilledLimitExceeded",
            }:
                # These jobs failed before query execution, so they have no
                # scan to count. Unknown missing statistics remain a hard stop.
                query_jobs += 1
                continue
            raise RuntimeError(
                "A completed project query job has no billed-byte count "
                f"(state={job.state}, error_reason={reason or 'unknown'})"
            )
        billed_bytes += int(value)
        query_jobs += 1
    return billed_bytes, query_jobs


def project_storage_usage(client: bigquery.Client, project_id: str) -> tuple[int, int]:
    stored_bytes = 0
    base_tables = 0
    for dataset in client.list_datasets(project=project_id):
        for item in client.list_tables(dataset.reference):
            if str(getattr(item, "table_type", "")).upper() not in {"TABLE", "MATERIALIZED_VIEW"}:
                continue
            table = client.get_table(item.reference)
            size = getattr(table, "num_bytes", None)
            if size is None:
                raise RuntimeError("A project table has no visible storage-byte count")
            stored_bytes += int(size)
            base_tables += 1
    return stored_bytes, base_tables
