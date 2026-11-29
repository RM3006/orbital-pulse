# Architecture

This document describes the current design and its trade-offs. Status is in
[ROADMAP.md](ROADMAP.md), reasons are in [docs/decisions.md](docs/decisions.md) and commands
are in [docs/operations.md](docs/operations.md).

## System overview

```mermaid
flowchart TB
    subgraph Local["Operator PC"]
        LL2[Launch Library 2] --> Client[Bounded Python client]
        Client --> Raw[Gzipped raw JSON, manifests, checksums]
        Raw --> State[SQLite state and observation history]
        State --> Export[Parquet generation and quality report]
        Export --> Snapshot[Content-addressed input snapshot]
        Chain[Dagster warehouse job]
    end
    subgraph BigQuery
        Archive[Raw-response archive]
        Source[Source tables per snapshot]
        Scratch[Candidate dbt models in scratch]
        Retained[Retained rows per release]
        Pointer[Active-release pointer and views]
    end
    Raw -. optional .-> Archive
    Snapshot --> Chain --> Source --> Scratch --> Retained --> Pointer
    Pointer --> App[Dash app on Render]
    Ping[Cloud Scheduler health ping] --> App
```

## Components

| Component | Responsibility | Code |
|---|---|---|
| CLI (`argparse`) | Entry point for every pipeline command | `pipelines/launch_atlas/cli.py` |
| LL2 client (`httpx`) | Bounded, quota-aware requests | `clients/ll2.py` |
| Ingestion | Saves raw responses, resumes runs, runs plans | `pipeline.py`, `windows.py` |
| Normalization (Pydantic, Polars) | Validates records and builds typed tables | `normalize.py`, `observations.py`, `time_precision.py` |
| State (SQLite) | Current records, history, plans and conflicts | `storage/state.py` |
| Exports and snapshots | Parquet generations and pinned warehouse inputs | `storage/exports.py`, `storage/snapshots.py` |
| Warehouse | Loads, builds, checks, publishes and rolls back | `warehouse/` |
| Local worker | Backfill first, then weekly refreshes | `worker.py`, `scripts/worker.ps1` |
| Hosted-worker test | One bounded tick with a BigQuery checkpoint | `cloud_worker.py`, `Dockerfile.worker` |
| dbt Core | Models, tests and metric definitions | `models/` |
| Dashboard (Plotly Dash) | Reads one validated release | `app/` |
| Terraform | Datasets, identities, access and cloud resources | `infra/terraform/` |

Paths without a folder prefix are under `pipelines/launch_atlas/`.

## Data lifecycle

### 1. Acquisition

- Only the HTTPS production API, version 2.3.0, is accepted. Request and pagination URLs
  are checked against allowed paths and parameters. Redirects are not followed.
- Each invocation allows 1 to 8 requests, including retries. A rolling ledger in
  `quota.json` allows 15 per hour across callers that share the data folder.
- Each response body is saved before parsing, gzipped, with a SHA-256 of the original
  bytes. A run manifest records every attempt, its timing and its status.
- `429` stores the wait time and pauses. `500`, `502`, `503` and `504` get at most three
  attempts; a wait over five seconds pauses the run for later. Three consecutive failures
  block further requests until someone investigates.
- A run is complete only when pagination ends. Pagination that cycles, moves backwards or
  changes the query is rejected.

### 2. Frozen plans

Plans store their query windows before the first request, so a resumed plan cannot drift.

| Plan | Windows |
|---|---|
| Backfill | Two passes for each year. A year reporting more than 250 records is split into months |
| Refresh | Previous 30 days; upcoming launches in whole calendar years covering the next 90 days; corrections by source update time, starting 48 hours before the last cursor (30 days back on the first run), up to 5 minutes ago, in parts of at most 30 days |
| Reconcile | One more pass for history windows whose passes disagreed |

Correction windows include suborbital records, so a change of scope is not hidden.

### 3. State and history

A complete, validated run is applied to SQLite in one transaction, and only once.

- A hash of the launch-relevant fields ignores media and counters.
- Sightings, content versions and observation events are separate. A return to earlier
  content is a new event.
- An older source update is ignored as stale. Two different contents with the same update
  time are recorded as a conflict, never silently chosen. Conflicts block publication.
- `rebuild-state` recreates state offline from complete raw runs into an empty folder.

### 4. Exports and input snapshots

- `state-export` writes a new Parquet folder, checks it, then moves the `active.json`
  pointer. A failed export leaves the previous one active.
- `input-snapshot` verifies the export, its checksums and every accepted raw page. Its ID is
  a hash of that content, including a hash of the transformation code and the Git commit.
- The code hash covers `pyproject.toml`, `uv.lock` and the Python, SQL, YAML, Jinja and
  Markdown files under `pipelines/launch_atlas/` and `models/`.

### 5. Warehouse build and publication

One Dagster job runs six steps in order. A failed step stops all later steps.

| Step | What happens |
|---|---|
| Acquire | Optionally runs a refresh plan, which must complete |
| Pin | Exports, creates the input snapshot and prepares a load plan |
| Load | Loads 11 Parquet tables into source tables named after the snapshot, with fixed job IDs |
| Build | Runs `dbt build` as a subprocess into uniquely named tables in the scratch dataset, then checks the results and the data |
| Retain | When publishing, copies 15 reporting relations into retained tables under a new release ID |
| Activate | Updates the release record and active pointer in one transaction |

Without `--publish`, the job stops after producing a candidate report. Publication requires
all of the following:

- every acquisition plan is complete, with no unresolved conflict;
- every enabled dbt model and test ran and passed, with no warnings, skips or failures;
- each reporting relation's row count is within 10% of the active release, or within five
  rows if that is larger;
- launch-attempt rows exist and there is exactly one coverage row;
- row counts and content hashes still match when the rows are retained;
- the active release is still the one the caller expected.

Table and view creation happens before the transaction. Stable views follow the pointer.
`warehouse-rollback` verifies an earlier retained release and selects it without rebuilding.
A preview mode publishes incomplete history to a separate, expiring namespace in scratch.

The integrated runner caps each query at 100 MB. The standalone dbt profile defaults to
1 GB. Both are per-query limits, not monthly spending limits.

### 6. Raw-response archive

`ll2_raw_response_pages` stores one row per HTTP response, with the exact body as `BYTES`,
its hash and request details. Loads use one fixed job ID per response, so repeating them is
safe, and they never create the table. The archive does not replace local raw files, local
state or the Parquet load that dbt reads.

## Dashboard

- Importing the app needs no credentials. The first page load reads the active pointer and
  the release manifest, which runs no query.
- It then runs one fixed `SELECT` over 11 retained relations and the launch-name source
  table of the same snapshot, after a dry run, with a 250 MB cap.
- It checks release and snapshot IDs, row counts and unique launch names before use. It
  keeps up to eight editions in memory; filters run no new query.
- If a reload fails, the page keeps the previous edition. There is no sample-data fallback.
- `/healthz` returns `ok` without touching BigQuery. It shows that the process is up, not
  that data loads.
- The map uses Plotly MapLibre with a CARTO base map, which the browser downloads.

| Mode | Used for | Credentials |
|---|---|---|
| `local` (default) | Running on the operator PC, on `127.0.0.1` only | Google user login impersonating the `sla-app-reader` identity; no key |
| `hosted` | Render, through Gunicorn | A key for `sla-render-reader` kept in Render's secret storage; the app rejects any other identity |

Both request the read-only BigQuery scope.

## Infrastructure

Terraform manages:

- six BigQuery datasets: `source`, `staging`, `core`, `marts`, `reporting` and `scratch`
  (new scratch tables expire after seven days);
- the protected, partitioned raw-response table;
- service accounts for ingestion, transformation, the worker and image builds, with
  dataset or repository roles, plus an optional Data Studio identity that is off by default;
- the two dashboard readers, each with query access and read access to `reporting` and
  `source` only;
- an image repository and, when an image is supplied, a one-task Cloud Run job;
- optionally, one Cloud Scheduler job that requests `/healthz` every five minutes;
- the Google APIs these need.

The readers, the health job and the Cloud Run job exist only when their variables are set.
See the [Terraform warning](docs/operations.md#terraform) before applying anything.

The integrated runner builds all dbt candidates in `scratch`. The `staging`, `core` and
`marts` datasets are used only by a standalone dbt run. dbt owns analytical tables and
views; the pipeline owns loads and release records; Terraform owns datasets and access.
Terraform state is a local, ignored file.

## Hosting and automation

| Piece | Design |
|---|---|
| Render free web service | Built from `render.yaml`; deploys automatically when checks pass |
| Cloud Scheduler | Public health request only; no data work |
| GitHub Actions `ci.yml` | Ruff, Pyright, offline tests (including `dbt parse`), CLI check and wheel build on Linux and Windows, without cloud credentials |
| GitHub Actions `render-keepalive.yml` | Standby health request, run only when a repository variable enables it |
| Windows tasks | Optional local schedules for the worker (every 5 minutes) and the guarded warehouse check (daily at 15:00) |

The guarded warehouse check publishes only a new, complete snapshot. It first requires the
free-tier scope confirmation and room under the monthly BigQuery allowances, keeping
20 GiB of query and 1 GiB of storage in reserve.

## Trade-offs

| Choice | Benefit | Cost |
|---|---|---|
| Local SQLite and files for state | Simple, replayable, no extra service | Collection depends on one PC and its disk |
| Load normalized Parquet, with a separate raw archive | dbt reads typed, checked tables | Two copies of the source data |
| Retain every release | Safe publication and quick rollback | Storage grows with each release |
| One source table set per snapshot | A load can never mix inputs | Nothing deletes old source tables |
| App reads BigQuery and caches in memory | No extra database or extract | A restart reloads data; queries use the free allowance |
| Free Render hosting with health pings | No hosting fee | No uptime guarantee; limited memory and hours |
| Run the warehouse chain locally | No paid runner or stored cloud keys | No unattended cloud refresh |

## Limitations

- Offset pagination can change while it is read. Two passes and correction overlap reduce
  this risk, without proving a source snapshot or worldwide completeness.
- The 15-per-hour ledger cannot see other users of the same public IP address.
- The hosted-worker checkpoint is a test design: its tables expire after two hours, and a
  run that stops before committing stays locked until reviewed. There is no durable hosted
  state or collection schedule.
- The launch labels the dashboard needs still come from a snapshot source table, not from a
  retained reporting relation.
