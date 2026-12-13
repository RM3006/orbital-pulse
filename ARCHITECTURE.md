# Architecture

This document describes the current design and its trade-offs. Status is in
[ROADMAP.md](ROADMAP.md), reasons are in [docs/decisions.md](docs/decisions.md) and commands
are in [docs/operations.md](docs/operations.md).

## System overview

```mermaid
flowchart TB
    Schedule[Cloud Scheduler, weekly] --> Job
    subgraph Job["Cloud Run job: one execution"]
        Restore[Restore saved state] --> Client[Bounded Python client]
        LL2[Launch Library 2] --> Client
        Client --> Raw[Gzipped raw JSON, manifests, checksums]
        Raw --> State[SQLite state and observation history]
        State --> Export[Parquet generation and quality report]
        Export --> Snapshot[Content-addressed input snapshot]
        Snapshot --> Chain[Dagster warehouse job]
        State --> Save[Save state]
    end
    subgraph BigQuery
        Saved[Saved worker state]
        Archive[Raw-response archive]
        Source[Source tables per snapshot]
        Scratch[Candidate dbt models in scratch]
        Retained[Retained rows per release]
        Pointer[Active-release pointer and views]
    end
    Saved --> Restore
    Save --> Saved
    Raw -. each response .-> Archive
    Chain --> Source --> Scratch --> Retained --> Pointer
    Pointer --> App[Dash app on Render]
    Ping[Cloud Scheduler health ping] --> App
    Job -. failure .-> Alert[Email alert from Cloud Monitoring]
```

The operator PC runs the same code for checks, the offline demo and backups. The cloud holds
the live worker state.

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
| Worker | Backfill first, then weekly refreshes, in bounded ticks | `worker.py` |
| Cloud pipeline job | Restores saved state, collects, publishes a changed release, saves state | `cloud_pipeline.py`, `warehouse/worker_checkpoint.py`, `warehouse/guards.py`, `Dockerfile.worker` |
| Local backups | A verified copy of the data folder | `scripts/backup_data.py` |
| dbt Core | Models, tests and metric definitions | `models/` |
| Dashboard (Plotly Dash) | Reads one validated release | `app/` |
| Terraform | Datasets, identities, access and cloud resources | `infra/terraform/` |

Paths without a folder prefix are under `pipelines/launch_atlas/`.

## Data lifecycle

### 1. Acquisition

- Only the HTTPS production API, version 2.3.0, is accepted. Request and pagination URLs
  are checked against allowed paths and parameters. Redirects are not followed.
- Each invocation allows 1 to 8 requests, including retries. A rolling ledger in
  `quota.json` allows 15 per hour across callers that share the data folder. The saved
  worker state carries the ledger from one cloud run to the next.
- Each response body is saved before parsing, gzipped, with a SHA-256 of the original
  bytes. A run manifest records every attempt, its timing and its status.
- `429` stores the wait time and pauses. `500`, `502`, `503` and `504` get at most three
  attempts; a wait over five seconds pauses the run for later. A transport error, including
  a 45-second timeout, is also tried at most three times. Every attempt counts toward the
  limit. Three consecutive failures block further requests until someone investigates.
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
- The database keeps each accepted record text once, compressed (schema 5). An unchanged or
  stale sighting keeps its content hash and raw page reference, and the current record is
  read from its latest event.
- `rebuild-state` recreates state offline from complete raw runs into an empty folder.

### 4. Exports and input snapshots

- `state-export` writes a new Parquet folder, checks it, then moves the `active.json`
  pointer. A failed export leaves the previous one active.
- `input-snapshot` verifies the export, its checksums and every accepted raw page. Its ID is
  a hash of that content, including a hash of the transformation code and the Git commit.
- The code hash covers `pyproject.toml`, `uv.lock` and the Python, SQL, YAML, Jinja and
  Markdown files under `pipelines/launch_atlas/` and `models/`.
- A container has no Git checkout. The image build records the commit only when the working
  tree had no uncommitted changes, and records none otherwise.
- A restored worker carries only the active export. A snapshot whose export generation is
  missing is re-pointed at the one present, because the content is identical.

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
state or the Parquet load that dbt reads. The cloud job archives every response it receives.

### 7. Cloud pipeline run

Cloud Scheduler starts the `sla-pipeline` Cloud Run job once a week. One execution:

1. **Claims** the saved state: one control row in the `state` dataset, held by one owner.
2. **Restores** the latest saved bundle: the SQLite database, worker state, request ledger,
   raw runs, snapshots and the active export. Its checksum must match.
3. **Collects** when a refresh is due, in worker ticks of at most 8 requests, under the shared
   limit of 15 an hour. It waits out a throttle for up to 25 minutes and stops after 6 ticks.
   A tick that fails saves the blocked worker and its ledger, then ends the execution as failed.
4. **Saves progress** after a complete refresh, before the warehouse step, so a crash there
   cannot lose accepted source data.
5. **Updates the release** when the validated inputs differ from the last ones handled. The
   free-allowance guard comes first: the account scope must be confirmed, and the month's
   queries and storage must leave room for the run. It then runs the warehouse chain above,
   publishing only if the job was told to.
6. **Commits** the new bundle, keeps it and the previous one, and deletes older bundles.

After a finished refresh, the next one is due 6.5 days later, so a weekly schedule is never a
minute early and skipped. Each distinct input is built once: a failed build is held for review
and not repeated on the next schedule. An execution exits with an error when a person is
needed: a held publication, a blocked worker or an unfinished refresh.

Ownership has no timeout and nothing takes over from a dead run, because a source request may
have been made and not recorded. A person releases the owner after reading the log. Saved
state is one bundle, with limits of 256 MiB compressed and 768 MiB restored.

## Dashboard

- Importing the app needs no credentials. The first page load reads the active pointer and
  the release manifest, which runs no query.
- It then runs one fixed `SELECT` over 11 retained relations and the launch-name source
  table of the same snapshot, after a dry run, with a 250 MB cap.
- It checks release and snapshot IDs, row counts and unique launch names before use. It
  keeps the two newest editions in memory and drops older ones; filters run no new query.
  A page opened before both of them keeps its view until it is reloaded.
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

- seven BigQuery datasets: `source`, `staging`, `core`, `marts`, `reporting`, `scratch` and
  `state` (new scratch tables expire after seven days; saved worker state has no expiry);
- the protected, partitioned raw-response table;
- service accounts for ingestion, transformation, the worker and image builds, with dataset or
  repository roles. The worker
  identity runs the whole job: it edits every dataset, creates query jobs, and reads project
  job and table metadata to check the free allowances;
- the two dashboard readers, each with query access and read access to `reporting` and
  `source` only;
- an image repository and, when an image is supplied, the one-task Cloud Run job
  (1 CPU, 4 GiB, a one-hour limit, no retries);
- optionally, one Cloud Scheduler job that requests `/healthz` every five minutes, and one
  that starts the pipeline job on Sundays at 04:00 Paris time, with an identity that may only
  start that job;
- the project-wide BigQuery daily query limit (0.03 TiB), as a quota preference;
- optionally, an email channel with two alert policies, one for a failed execution and one for
  a scheduler error, and the monthly budget alert, which is adopted by import;
- the Google APIs these need.

The readers, the health job, the Cloud Run job, the schedule, the alerts and the budget exist
only when their variables are set. The operator's values, including an email address and the
billing account, live in ignored `.auto.tfvars.json` files, never in Git. See the
[Terraform warning](docs/operations.md#terraform) before applying anything.

The integrated runner builds all dbt candidates in `scratch`. The `staging`, `core` and
`marts` datasets are used only by a standalone dbt run. dbt owns analytical tables and
views; the pipeline owns loads and release records; Terraform owns datasets and access.
Terraform state is in a versioned Cloud Storage bucket created outside Terraform
(decision 093).

## Hosting and automation

| Piece | Design |
|---|---|
| Render free web service | Built from `render.yaml`; deploys automatically when checks pass |
| Cloud Scheduler | A public health request every five minutes, and the weekly start of the pipeline job |
| Cloud Run job | The whole path from the API call to publication, once a week |
| Cloud Monitoring and Cloud Billing | Email when an execution fails or the scheduler cannot start it; a monthly budget alert. Neither stops spending |
| GitHub Actions `ci.yml` | Ruff, Pyright, offline tests (including `dbt parse`), CLI check and wheel build on Linux and Windows. A separate Linux job runs Terraform format, validation and the mocked tests in a clean checkout. No job has cloud credentials |
| GitHub Actions `render-keepalive.yml` | Standby health request, run only when a repository variable enables it |
| Windows tasks | The earlier local schedules for the worker and the guarded warehouse check, now disabled. Running them alongside the cloud job would spend the shared request allowance twice and let two copies of the state drift apart |

The guarded warehouse check publishes only a new, complete snapshot. It first requires the
free-tier scope confirmation and room under the monthly BigQuery allowances, keeping
20 GiB of query and 1 GiB of storage in reserve. The cloud job applies the same check.

## Trade-offs

| Choice | Benefit | Cost |
|---|---|---|
| SQLite and files for state, saved whole to BigQuery between runs | Simple, replayable, no extra service or server | Each run restores the whole state, and size limits apply |
| Load normalized Parquet, with a separate raw archive | dbt reads typed, checked tables | Two copies of the source data |
| Retain every release | Safe publication and quick rollback | Storage grows with each release |
| One source table set per snapshot | A load can never mix inputs | Nothing deletes old source tables |
| App reads BigQuery and caches in memory | No extra database or extract | A restart reloads data; queries use the free allowance |
| Free Render hosting with health pings | No hosting fee | No uptime guarantee; limited memory and hours |
| One weekly Cloud Run job for the whole path | Unattended, nothing to keep alive, within the free allowances | One owner at a time: an interrupted run blocks the next until a person releases it |
| Email alerts and a budget alert | Free, and a failure reaches the owner | They warn only; a week without a run is not noticed |

## Limitations

- Offset pagination can change while it is read. Two passes and correction overlap reduce
  this risk, without proving a source snapshot or worldwide completeness.
- The 15-per-hour ledger cannot see other users of the same public IP address. Cloud Run
  uses shared outgoing addresses, so the source may count other callers against the same
  allowance. The worker waits when it is throttled.
- The saved state is one bundle restored whole each run, within 256 MiB compressed and
  768 MiB restored. A run that stops before saving stays locked until a person releases it,
  and nothing takes over automatically.
- The failure alerts cover an execution that fails and a scheduler that logs an error.
  Cloud Monitoring alert windows are limited to about 25 hours, so nothing notices a week in
  which no run happened and nothing was logged.
- The daily BigQuery query limit is approximate and covers queries only. The budget alert
  follows Google's cost data, which can lag.
- The launch labels the dashboard needs still come from a snapshot source table, not from a
  retained reporting relation.
