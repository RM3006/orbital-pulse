# Operations guide

How to install, run, check, publish, deploy and recover the project. Run commands in
PowerShell from the repository root unless stated otherwise. Design is in
[Architecture](../ARCHITECTURE.md); current status is in the [Roadmap](../ROADMAP.md).

## How to read this guide

**Was it tested?**

| Label | Meaning |
|---|---|
| **Tested** | Ran successfully on 2026-11-28, or on the date shown with the label. Commands that write pipeline data used a temporary data folder |
| **Not run** | Taken from the code or configuration; not run in that review |
| **Unverified** | A website step; check the button names on screen |

**What can it affect?** Commands with no effect label work locally without calling a service.

| Label | Meaning |
|---|---|
| `DOWNLOADS` | Downloads packages or tools |
| `LIVE API` | Calls Launch Library 2 and uses the shared allowance of 15 requests per hour |
| `CLOUD READ` | Calls Google Cloud with your credentials; queries use the free allowance. The billing account is paid, so use above an allowance is charged |
| `CHANGES` | Changes cloud resources, GitHub, Windows or the public app. Check twice |
| `DO NOT RUN` | Blocked until the stated condition is met |

Commands that accept `--data-dir` use `./data`, or `LOCAL_DATA_DIR`, when it is omitted.
Command-line help works for every command: add `--help`.

## Contents

1. [First-time setup](#first-time-setup)
2. [Checks](#checks)
3. [Offline demo](#offline-demo)
4. [Run the dashboard locally](#run-the-dashboard-locally)
5. [Collect data](#collect-data)
6. [State, exports and snapshots](#state-exports-and-snapshots)
7. [Local worker](#local-worker)
8. [Warehouse and releases](#warehouse-and-releases)
9. [dbt](#dbt)
10. [Terraform](#terraform)
11. [Hosted app](#hosted-app)
12. [Cloud pipeline](#cloud-pipeline)
13. [Billing and spending limits](#billing-and-spending-limits)
14. [Git and releases of code](#git-and-releases-of-code)
15. [Pipeline map](#pipeline-map)
16. [Data folder](#data-folder)
17. [Troubleshooting and recovery](#troubleshooting-and-recovery)

## First-time setup

### Tools

| Tool | Version | Needed for |
|---|---|---|
| Git | Any recent | Everything |
| [uv](https://docs.astral.sh/uv/) | 0.11.17 is used by CI | Python 3.12 and packages |
| [Terraform](https://developer.hashicorp.com/terraform/install) | 1.13.1 or later, below 2 | Infrastructure |
| [Google Cloud CLI](https://cloud.google.com/sdk/docs/install) | Any recent | Cloud work only |
| [GitHub CLI](https://cli.github.com/) | Any recent | Optional, for pull requests and workflows |

Windows is needed for the PowerShell scripts and scheduled tasks. The Python checks also
run on Linux in CI.

### Get the code

**Not run.** `DOWNLOADS`

```powershell
git clone https://github.com/RM3006/orbital-pulse.git
```

```powershell
Set-Location orbital-pulse
```

### Install packages

**Tested** from the local package cache, skipping only `gunicorn`, which was not cached.
`DOWNLOADS`

```powershell
uv sync --locked --group warehouse --group app --python 3.12
```

Expected: uv ends without errors and creates `.venv`.

**Always include both groups.** `uv sync` removes anything not requested: a plain
`uv sync --locked` would remove 135 packages here, including dbt, Dagster and Dash, so the
type checks and tests would fail. After setup, use `uv run --no-sync` so commands do not
change the environment.

### Local settings file

**Not run.** Create it only if it does not exist, then edit it. It is ignored by Git.

```powershell
if (-not (Test-Path .env.local)) { Copy-Item .env.example .env.local }
```

| Variable | Used by | Meaning |
|---|---|---|
| `LAUNCH_ATLAS_MODE` | CLI | Only `local` is accepted |
| `LL2_BASE_URL` | CLI | Only the production LL2 2.3.0 address is accepted |
| `LL2_USER_AGENT` | CLI | Identifies the application to LL2; at least 12 characters. Keep names and email addresses out of it; check this line in an older `.env.local` |
| `LOCAL_DATA_DIR` | CLI | Data folder |
| `GCP_PROJECT_ID`, `GCP_LOCATION` | Warehouse, worker task, scripts | Project identifier and BigQuery location; not secrets |
| `BIGQUERY_FREE_TIER_SCOPE` | Scheduled publication, cloud pipeline, checkpoint test | Set `single-project-confirmed` only after confirming that no other project uses this BigQuery billing account |
| `DBT_TARGET_DATASET` | Standalone dbt | Default dataset |
| `ATLAS_PROJECT_ID`, `ATLAS_READER_SERVICE_ACCOUNT` | Dashboard | Optional overrides |

Other variables read by the code: `ATLAS_AUTH_MODE` (`local` or `hosted`),
`GOOGLE_APPLICATION_CREDENTIALS` and `CLOUDSDK_CONFIG` (credential location);
`RUN_BIGQUERY_INTEGRATION` (opt-in cloud tests). The dbt project and profile read
`DBT_SOURCE_DATASET`, `DBT_STAGING_DATASET`, `DBT_CORE_DATASET`, `DBT_MARTS_DATASET`,
`DBT_TARGET_DATASET` and `DBT_MAXIMUM_BYTES_BILLED`; the warehouse runner sets them itself.
The cloud pipeline reads `GCP_PROJECT_ID`, `GCP_LOCATION`, `BIGQUERY_DATASET_PREFIX`,
`PIPELINE_PUBLISH` (`true` to publish), `BIGQUERY_FREE_TIER_SCOPE` and `LOCAL_DATA_DIR`.
The image records its build commit in `SOURCE_COMMIT`.

**The CLI and dashboard do not load `.env.local` by themselves.**

### Load cloud settings into the current session

Run this before cloud commands and Terraform. **Tested** with a dummy settings file.

```powershell
Get-Content .env.local | Where-Object { $_ -match '^(GCP_PROJECT_ID|GCP_LOCATION)=' } | ForEach-Object {
    $name, $value = $_ -split '=', 2
    Set-Item "Env:$name" $value.Trim().Trim('"')
}
$env:TF_VAR_project_id = $env:GCP_PROJECT_ID
$env:TF_VAR_location = $env:GCP_LOCATION
```

### Google Cloud sign-in

**Not run.** `CLOUD READ` Opens a browser sign-in and stores your Application Default
Credentials (ADC) outside the repository, at
`%APPDATA%\gcloud\application_default_credentials.json`.

```powershell
gcloud auth application-default login --scopes=https://www.googleapis.com/auth/cloud-platform --project=$env:GCP_PROJECT_ID --billing-project=$env:GCP_PROJECT_ID
```

Leave `GOOGLE_APPLICATION_CREDENTIALS` unset so libraries find this login. The scope allows
many request types; what you can actually do depends on your account's permissions. Never
copy credentials into the repository, `.env.local`, logs or chat.

A narrower, BigQuery-only sign-in helper exists but is not used. It needs your own desktop
OAuth client file and refuses to replace an existing login. **Not run.**

```powershell
uv run --no-sync python -m launch_atlas.warehouse.local_adc --client-secrets '<path-to-client-file.json>' --project-id $env:GCP_PROJECT_ID
```

## Checks

Run these before committing. CI runs the first six on Windows and Linux.

| Check | Expected |
|---|---|
| Ruff lint | `All checks passed!` |
| Ruff format | All files already formatted |
| Pyright | `0 errors` |
| Offline tests | All pass; cloud and live tests are excluded. About two minutes |
| Offline doctor | JSON with `"network_used": false` |
| Wheel build | `Successfully built` |

**Tested.**

```powershell
uv run --no-sync ruff check .
```

```powershell
uv run --no-sync ruff format --check .
```

```powershell
uv run --no-sync pyright
```

```powershell
uv run --no-sync python -m pytest -m "not integration and not live" --basetemp .pytest-tmp
```

```powershell
uv run --no-sync python -m launch_atlas doctor --offline
```

```powershell
uv build --wheel
```

To apply automatic fixes, **not run**: `uv run --no-sync ruff check --fix .`, then
`uv run --no-sync ruff format .`.

The tests block network connections. They include `dbt parse` and checks that this guide
covers every CLI command and script. The installed package also provides the `launch-atlas`
command, equivalent to `python -m launch_atlas`.

Terraform checks, **tested**; they use a mocked provider and change nothing in the cloud:

```powershell
terraform -chdir=infra/terraform fmt -check -recursive
```

```powershell
terraform -chdir=infra/terraform validate
```

```powershell
terraform -chdir=infra/terraform test
```

### Cloud integration tests

**Not run.** `CLOUD READ` `CHANGES` They use expiring BigQuery scratch tables and the free
allowance. Load the cloud settings first. The checkpoint test also needs
`BIGQUERY_FREE_TIER_SCOPE`; set it only if the statement above is true.

```powershell
$env:RUN_BIGQUERY_INTEGRATION = '1'
uv run --no-sync python -m pytest tests/test_bigquery_releases.py tests/test_reporting_pipeline.py -m integration --basetemp .pytest-tmp
```

```powershell
$env:BIGQUERY_FREE_TIER_SCOPE = 'single-project-confirmed'
uv run --no-sync python -m pytest tests/test_worker_checkpoint.py -m integration -s --basetemp data/pc
```

```powershell
Remove-Item Env:RUN_BIGQUERY_INTEGRATION, Env:BIGQUERY_FREE_TIER_SCOPE -ErrorAction SilentlyContinue
```

The checkpoint test deliberately leaves one simulated claim locked until it deletes its
tables.

## Offline demo

**Tested.** No network or cloud account. It rebuilds three launches from 1957.

```powershell
uv run --no-sync python -m launch_atlas import-raw --input tests/fixtures/ll2_history_1957.json --observed-at 2026-11-01T17:04:49.556708+00:00 --orbital-only --run-id demo-1957
```

```powershell
uv run --no-sync python -m launch_atlas replay --run-id demo-1957
```

Expected: `"records_fetched": 3`, then a quality report with `"passed": true`. Output is in
`data/raw/ll2/demo-1957/` and `data/normalized/demo-1957/`. An existing run ID is refused;
run `replay` only. `--orbital-only` records that the page came from an orbital query.

## Run the dashboard locally

**Needs:** installed packages, the Google sign-in above, and permission to impersonate the
`sla-app-reader` identity. See [Terraform](#terraform) for the identity.

Startup and the health check were **tested**; loading data was **not run**. `CLOUD READ`
Opening the page runs one query of up to 250 MB per new release.

```powershell
uv run --no-sync python -m launch_atlas.app
```

Open <http://127.0.0.1:8050>. For another port, add `--port 8051`. Stop with Ctrl+C.

Expected: a connecting message, then five pages. Page views check for a new release at most
every four hours; **Reload latest release** checks at once. It never refreshes source data or
the warehouse. Check the process. Like a page view, this also starts loading the active
release, in the background (decision 098):

```powershell
curl.exe -s http://127.0.0.1:8050/healthz
```

Expected: `ok`.

### Browser acceptance check

**Not run.** `DOWNLOADS` `CLOUD READ` Keep the app running, then in another terminal:

```powershell
uv run --no-sync playwright install chromium
```

```powershell
uv run --no-sync python scripts/verify_atlas_app.py --url http://127.0.0.1:8050 --output data/app-review
```

It checks all five pages at several widths and their controls, and saves screenshots and
`acceptance.json` to the output folder. It only accepts a local address.

## Collect data

**Before any live command:** allow for the shared limit of 15 requests per hour, including
retries. Never use a second data folder to get around it. Pause the [local
worker](#local-worker) if it is enabled.

Exit codes: `0` complete; `2` stopped safely and incomplete, so resume later; `1` failed.

### Small test requests

**Not run.** `LIVE API`

```powershell
uv run --no-sync python -m launch_atlas smoke --source ll2 --window recent --max-requests 2
```

`--window` accepts `recent`, `history` (1957) or `upcoming`. The default page size is 5.
Continue an unfinished run with `--resume --run-id <id>`.

```powershell
uv run --no-sync python -m launch_atlas backfill --start-year 1957 --end-year 1957 --page-size 100 --max-requests 2 --run-id history-example
```

```powershell
uv run --no-sync python -m launch_atlas backfill --resume --run-id history-example --max-requests 2
```

A resumed run keeps its saved query and page size.

### Planned collection

Plans save their windows before any request. Use a new plan ID for each new plan.

**Tested** (planning is offline):

```powershell
uv run --no-sync python -m launch_atlas plan-backfill --plan-id history-1957-2026 --start-year 1957 --end-year 2026
```

```powershell
uv run --no-sync python -m launch_atlas plan-refresh --plan-id '<new-refresh-id>'
```

**Not run.** `LIVE API` Run or resume a plan until the output shows `"complete": true`:

```powershell
uv run --no-sync python -m launch_atlas run-plan --plan-id '<plan-id>' --max-requests 8
```

Add `--archive-raw-to-bigquery` to also store each response in BigQuery (`CHANGES`; needs the
cloud settings).

When two history passes disagree, add another pass. **Tested** only for the refusal
`No completed unreconciled windows are available`; creating a pass was not run.

```powershell
uv run --no-sync python -m launch_atlas plan-reconcile --parent-plan-id '<plan-id>' --plan-id '<new-reconcile-id>'
```

Then run the new plan with `run-plan`.

## State, exports and snapshots

All are offline and **tested**.

| Task | Result |
|---|---|
| Show state | Revision, plans, row counts and conflicts |
| Merge one run | Applies a complete, valid raw run to state, once |
| Export | A checked Parquet folder; `exports/active.json` moves only if it passes |
| Snapshot | A verified input snapshot ID for the warehouse |
| Prepare a load | A local load plan; no cloud call |
| Rebuild | State and export rebuilt from raw runs into an empty folder |

```powershell
uv run --no-sync python -m launch_atlas state-status
```

```powershell
uv run --no-sync python -m launch_atlas state-merge --run-id '<run-id>'
```

```powershell
uv run --no-sync python -m launch_atlas state-export
```

```powershell
uv run --no-sync python -m launch_atlas input-snapshot
```

```powershell
uv run --no-sync python -m launch_atlas warehouse-prepare --snapshot-id '<snapshot-id>'
```

```powershell
uv run --no-sync python -m launch_atlas rebuild-state --output-dir data/rebuild-check
```

`rebuild-state` uses complete live runs only and refuses a non-empty folder. To include an
offline import, add `--include-run-id <id>` once per run.

## Local worker

> Once the [cloud pipeline](#cloud-pipeline) state is seeded, **do not run the local
> worker**. Two copies would spend the shared request allowance twice and drift apart.

The worker first finishes a saved backfill plan, then refreshes weekly. Before its first
weekly wait, it replays all raw data and compares the result. It only collects data; it
never builds or publishes the warehouse.

### Worker commands

The four offline commands are **tested**.

```powershell
uv run --no-sync python -m launch_atlas worker-init --history-plan-id '<backfill-plan-id>'
```

```powershell
uv run --no-sync python -m launch_atlas worker-status
```

```powershell
uv run --no-sync python -m launch_atlas worker-stop
```

```powershell
uv run --no-sync python -m launch_atlas worker-resume --reason 'Describe what you checked and fixed'
```

`worker-stop` takes effect after the current batch. `worker-resume` needs a reason of at
least 10 characters; it clears the failure stop and keeps quota records.

**Not run.** `LIVE API` One tick does at most 8 requests, and only when work is due:

```powershell
uv run --no-sync python -m launch_atlas worker-tick
```

Add `--archive-raw-to-bigquery` to store each response in BigQuery (`CHANGES`).

### Windows task for the worker

The task runs `worker-tick` every five minutes and at sign-in, as your signed-in user, while
the PC is awake. If `.env.local` has both cloud settings, it also archives raw responses.

`worker.ps1 -Action Status` was **run and refused**, because the registered task points to an
old folder. See
[Fix the old Windows task registrations](#fix-the-old-windows-task-registrations). The other
actions are **not run**.

| Action | Effect |
|---|---|
| Status | Shows worker and task status |
| Install | `CHANGES` `LIVE API` Registers the task **and starts it at once**; overdue work calls the API immediately |
| Stop | `CHANGES` Requests a stop and disables the task |
| Resume | `CHANGES` Resumes with a reason and starts the task |
| Uninstall | `CHANGES` Stops and removes the task; data is kept |

```powershell
.\scripts\worker.ps1 -Action Status
```

```powershell
.\scripts\worker.ps1 -Action Install -HistoryPlanId p2-history-1957-2026
```

```powershell
.\scripts\worker.ps1 -Action Stop
```

```powershell
.\scripts\worker.ps1 -Action Resume -Reason 'Describe what you checked and fixed'
```

```powershell
.\scripts\worker.ps1 -Action Uninstall
```

### Fix the old Windows task registrations

Both project tasks were registered for an earlier folder. The scripts refuse to control a
task that belongs to another folder. First see where each task points; **tested** with an
equivalent read:

```powershell
Get-ScheduledTask -TaskName 'OrbitalPulse-*' | ForEach-Object { "$($_.TaskName): $($_.State), $($_.Actions[0].WorkingDirectory)" }
```

**Not run.** `CHANGES` Only if the folder is the old one, remove the registrations. Project
data is not touched.

```powershell
Unregister-ScheduledTask -TaskName 'OrbitalPulse-LL2' -Confirm:$false
```

```powershell
Unregister-ScheduledTask -TaskName 'OrbitalPulse-Warehouse' -Confirm:$false
```

Reinstall only if you want scheduling again: the worker first, then the warehouse check.
Read the warning on **Install** above.

## Warehouse and releases

**Needs:** both package groups, cloud settings, Google sign-in, applied Terraform resources
and room under the free allowances (1 TiB of queries and 10 GiB of storage per month for
the billing account). Stop the worker first so local data cannot change during the run:

```powershell
uv run --no-sync python -m launch_atlas worker-stop
```

Everything below that touches BigQuery is **not run** in this review.

### Target options

Leave these at their defaults for production.

| Option | Commands | Default and use |
|---|---|---|
| `--project-id`, `--location` | Warehouse commands, `run-plan` and `worker-tick` archiving | From `GCP_PROJECT_ID` and `GCP_LOCATION`. `warehouse-load` requires both; `warehouse-prepare` uses placeholders |
| `--dataset-prefix` | `warehouse-prepare`, `warehouse-load`, `warehouse-run`, `warehouse-rollback`, `warehouse-raw-archive`, `run-plan`, `worker-tick` | `space_launch_atlas`: the start of every dataset name |
| `--reporting-dataset` | `warehouse-run`, `warehouse-rollback` | `<prefix>_reporting` |
| `--reporting-prefix` | `warehouse-run`, `warehouse-rollback` | Empty: added to reporting table names |

`--preview` cannot be combined with `--reporting-dataset`, `--reporting-prefix` or
`--refresh-plan-id`.

### Build and check a candidate

`CLOUD READ` `CHANGES` Loads source tables and builds in the scratch dataset. It does not
change the published release.

```powershell
uv run --no-sync python -m launch_atlas warehouse-run --data-dir data
```

Expected: `"status": "candidate_built"`, `"candidate_validation_passed": true` and the
reporting row counts. To collect first, add
`--refresh-plan-id <id> --max-requests <1-8>` (`LIVE API`); an incomplete refresh stops the
run.

Results are in `data/warehouse/runs/<run-id>/`: check `result.json`,
`candidate-evidence.json`, the recorded query bytes and, on failure, `failure.json` and
`logs/dbt.log`. Candidate and publication runs each use query allowance.

### Find the current release

**Tested.** Reads the newest local production record; it does not query BigQuery. The live
dashboard also shows its release.

```powershell
Get-ChildItem data\warehouse\runs\*\release-manifest.json | Sort-Object LastWriteTime | ForEach-Object { Get-Content $_ -Raw | ConvertFrom-Json } | Where-Object { -not $_.preview } | Select-Object -Last 1 -ExpandProperty release_id
```

### Publish

`CHANGES` **This changes what the public dashboard shows.** Publishing validates again, so
one run is enough once the query allowance is checked.

```powershell
uv run --no-sync python -m launch_atlas warehouse-run --data-dir data --publish --expected-active '<current-release-id>'
```

Expected: `"status": "published"`, or `already_active`. If the active release changed, the
run is rejected. Only a new, empty release namespace uses `--expected-active none`; the
existing production namespace does not.

If a row count moved more than the allowed 10% or five rows, publication stops. Investigate
the change; do not just raise the limit. Never edit the pointer or retained rows by hand.

### Roll back

`CHANGES` Selects an earlier retained release after re-checking it; nothing is rebuilt.

```powershell
uv run --no-sync python -m launch_atlas warehouse-rollback --release-id '<earlier-release-id>' --expected-active '<current-release-id>'
```

Afterwards, press **Reload latest release** in the dashboard.

### Preview of incomplete history

`CHANGES` Only for a snapshot whose history is **incomplete**; a complete one is refused.
Tables go to the expiring scratch dataset.

```powershell
uv run --no-sync python -m launch_atlas warehouse-run --data-dir data --publish --preview --expected-active none
```

### Load source tables only

`CHANGES` Loads a prepared snapshot without building or publishing.

```powershell
uv run --no-sync python -m launch_atlas warehouse-load --snapshot-id '<snapshot-id>' --project-id $env:GCP_PROJECT_ID --location $env:GCP_LOCATION
```

### Archive raw responses

`CHANGES` Uploads local live responses to the raw-response table. Repeating it is safe. The
table must already exist.

```powershell
uv run --no-sync python -m launch_atlas warehouse-raw-archive --all-runs --data-dir data
```

Use `--run-id <id>` instead of `--all-runs` for selected runs; repeat it as needed.

### Guarded daily warehouse check

> The [cloud pipeline](#cloud-pipeline) replaces this task, which is disabled. **Do not
> install or run it** while the cloud holds the live state.

The check publishes only when the worker is waiting for its weekly run, the input changed,
the scope is confirmed and the monthly allowances keep 20 GiB of query and 1 GiB of storage
in reserve. It writes a log in `data/warehouse/schedule/`.

`warehouse-weekly.ps1 -Action Status` was **run and refused** because of the old
registration described above. The other actions are **not run**.

| Action | Effect |
|---|---|
| Status | Shows the task |
| DryRun | Runs local checks and may write a snapshot and a log; no BigQuery call |
| Run | `CHANGES` Runs the check now and **can publish** |
| Install | `CHANGES` Registers the daily 15:00 task. The worker task must exist and be enabled |

```powershell
.\scripts\warehouse-weekly.ps1 -Action Status
```

```powershell
.\scripts\warehouse-weekly.ps1 -Action DryRun
```

```powershell
.\scripts\warehouse-weekly.ps1 -Action Run
```

```powershell
.\scripts\warehouse-weekly.ps1 -Action Install
```

The PowerShell script calls `scripts/warehouse_weekly.py`; only its `--help` was tested.
Run directly, without options it behaves like **Run** and **can publish**. With
`--dry-run` it behaves like **DryRun**:

```powershell
uv run --no-sync python scripts/warehouse_weekly.py --dry-run
```

## dbt

The supported way to build models is `warehouse-run`, which pins the input snapshot. A bare
`dbt build` is refused without a valid `input_snapshot_id`.

### Profile

Create a private profile once, without replacing an existing one. **Not run** with this
path.

```powershell
if (-not (Test-Path data\dbt\profiles\profiles.yml)) { New-Item -ItemType Directory -Force data\dbt\profiles | Out-Null; Copy-Item models\profiles.yml.example data\dbt\profiles\profiles.yml }
```

### Parse and browse the documentation

**Tested** with a temporary profile folder and no credentials. Run `parse` first.

```powershell
uv run --no-sync dbt parse --project-dir models --profiles-dir data/dbt/profiles
```

```powershell
uv run --no-sync dbt docs generate --no-compile --empty-catalog --project-dir models --profiles-dir data/dbt/profiles
```

```powershell
uv run --no-sync dbt docs serve --project-dir models --profiles-dir data/dbt/profiles --port 8080
```

Open <http://127.0.0.1:8080> and stop with Ctrl+C. You see descriptions, lineage and the
dashboard exposure. With an empty catalog, warehouse column types and statistics are
missing. Publishing this site online is not set up.

Write model and column descriptions in the YAML files under `models/`, and longer metric
definitions in `models/marts/docs.md`. dbt does not read a documentation block file placed
directly in `models/`.

### Check the BigQuery connection

**Not run.** `CLOUD READ` Needs the cloud settings and Google sign-in.

```powershell
uv run --no-sync dbt debug --project-dir models --profiles-dir data/dbt/profiles
```

## Terraform

Files are in `infra/terraform/`. State is in a Cloud Storage bucket; see
[Terraform state](#terraform-state).

> **Warning: check every plan for deletions.** Optional resources default to **off**. If a
> variable that created one is missing, the plan proposes to **delete** it, including the
> dashboard reader identities, the health job or the Cloud Run job. If a plan shows a
> deletion you did not intend, stop.

### Variables

| Variable | Default | Controls |
|---|---|---|
| `project_id`, `location` | Required | Existing project and BigQuery location |
| `dataset_prefix` | `space_launch_atlas` | Dataset names |
| `enable_app_reader`, `app_reader_operator` | Off, empty | Local dashboard reader and who may impersonate it |
| `enable_render_reader` | Off | Hosted dashboard reader |
| `enable_render_keepalive` | Off | Cloud Scheduler health job |
| `worker_image_uri` | Empty | Cloud Run pipeline job; empty means no job |
| `pipeline_publish` | Off | Whether the cloud pipeline publishes, or only builds candidates |
| `bigquery_free_tier_scope` | `unknown` | `single-project-confirmed` lets the pipeline build |
| `bigquery_daily_query_limit_mib` | `31457` | Project-wide BigQuery query limit per day, in MiB (0.03 TiB) |
| `enable_failure_alert`, `notification_email` | Off, empty | Emails you when an execution fails or the scheduler cannot start it. The address stays out of Git |
| `enable_budget_alert`, `billing_account_id`, `monthly_budget_eur`, `budget_alert_thresholds` | Off, empty, `5`, `[0.5, 0.9, 1.0, 1.5]` | The monthly budget alert as code; adopt the existing one by import |
| `enable_pipeline_schedule`, `pipeline_schedule` | Off, `0 4 * * 0` | Cloud Scheduler job that starts the pipeline: once a week, Sunday 04:00 Paris time (the cron runs in the `Europe/Paris` zone, so it follows summer and winter time) |

On the operator PC, ignored files keep the flags set: `app-reader.auto.tfvars.json`,
`render-reader.auto.tfvars.json` and `render-keepalive.auto.tfvars.json`, and since
2026-12-03 `pipeline.auto.tfvars.json` for the pipeline job, its schedule, the failure
alert and the budget. A plan run without these values proposes to **delete** what they
turn on. Change a value, such as `worker_image_uri` for a new image, by editing that file.

`pipeline.auto.tfvars.json` holds your email address and billing account number, so it must
stay out of Git; `.gitignore` covers `*.tfvars.json`. To create it, set the `TF_VAR_` values
named in the file in one terminal, at the project root, then run this command. It was
**tested**: it refuses to write anything, and prints what is missing, unless every value is set.
A plan from a new terminal should then show no changes. `terraform test` also loads this
file, so each test file fixes every setting itself; a test must never depend on it.

```powershell
$names = 'worker_image_uri','bigquery_free_tier_scope','pipeline_publish','enable_pipeline_schedule','enable_failure_alert','notification_email','enable_budget_alert','billing_account_id'; $missing = $names | Where-Object { -not (Get-Item "Env:TF_VAR_$_" -ErrorAction SilentlyContinue) }; if ($missing) { "Not written. Missing: $($missing -join ', ')" } else { $o = [ordered]@{}; foreach ($n in $names) { $v = (Get-Item "Env:TF_VAR_$n").Value; $o[$n] = if ($v -in 'true','false') { $v -eq 'true' } else { $v } }; [System.IO.File]::WriteAllText("$PWD\infra\terraform\pipeline.auto.tfvars.json", ($o | ConvertTo-Json), (New-Object System.Text.UTF8Encoding $false)); 'Written.' }
```

The image address is `europe-west1-docker.pkg.dev/<project-id>/space-launch-atlas/ll2-worker:<tag>`;
`scripts/cloud_build_worker.py` prints it when a build ends. Run Terraform commands from
the project root with `-chdir=infra/terraform`, or from `infra/terraform` without it.

`infra/terraform/terraform.tfvars.example` shows the basic values; Terraform does not load
it automatically.

### Operator permissions

Your signed-in account must be allowed to enable APIs, manage service accounts, manage
BigQuery datasets and their access, and grant project roles. Typical broad roles are
Service Usage Admin, Service Account Admin, BigQuery Admin and Project IAM Admin; a narrower
custom role is better. Terraform does not grant these to you.

### Terraform state

Since 2026-12-06 the state is kept in the Cloud Storage bucket
`<project-id>-terraform-state` in `europe-west1`, named in `infra/terraform/versions.tf`
(decision 093). Terraform locks it during a plan or an apply. The bucket keeps object
versions; its lifecycle rule, `infra/state-bucket-lifecycle.json`, deletes a version once
11 newer ones exist, so the live state and the 10 newest older versions stay. Public access
is blocked. The bucket was made with `gcloud`, outside Terraform, because Terraform needs it
before it can run. It holds well under 1 MB in a region outside the Always Free storage
regions, so it costs a fraction of a cent a month.

`CHANGES` Create the bucket, once, **tested** 2026-12-06:

```powershell
gcloud storage buckets create "gs://$env:GCP_PROJECT_ID-terraform-state" --project $env:GCP_PROJECT_ID --location europe-west1 --uniform-bucket-level-access --public-access-prevention
```

```powershell
gcloud storage buckets update "gs://$env:GCP_PROJECT_ID-terraform-state" --versioning --lifecycle-file infra/state-bucket-lifecycle.json
```

`CHANGES` Copy a local state into the bucket, once, **tested** 2026-12-06. Terraform then
empties the local `terraform.tfstate` and moves its last content into
`terraform.tfstate.backup`, replacing the older backup there. That local copy is only a
spare: never apply from it. Afterwards, a plan should show no changes:

```powershell
terraform -chdir=infra/terraform init -migrate-state -force-copy -input=false
```

`CLOUD READ` List the stored versions, **tested** 2026-12-06:

```powershell
gcloud storage ls --all-versions "gs://$env:GCP_PROJECT_ID-terraform-state/**"
```

To undo a wrong apply, the usual fix is a corrected configuration and a new apply. Copying
an older version back over the live one is a last resort: the older state no longer matches
what exists in the cloud, so review a plan before any apply.

### Initialize, plan and apply

`init`, `plan` and `apply` were **tested** on 2026-12-07; `import` was not run in this
review. Load the cloud settings first.

`DOWNLOADS` when providers are not installed. It also connects to the state bucket:

```powershell
terraform -chdir=infra/terraform init -input=false
```

Only for a new checkout adopting datasets that already exist (`CHANGES` the shared state), import
each one. Example for `source`; repeat for `staging`, `core` and `marts`:

```powershell
terraform -chdir=infra/terraform import 'google_bigquery_dataset.layer[\"source\"]' "projects/$env:GCP_PROJECT_ID/datasets/space_launch_atlas_source"
```

`CLOUD READ`

```powershell
terraform -chdir=infra/terraform plan -out change.tfplan
```

```powershell
terraform -chdir=infra/terraform show change.tfplan
```

`CHANGES` Apply only the plan you reviewed:

```powershell
terraform -chdir=infra/terraform apply -input=false change.tfplan
```

Expected after a follow-up plan: no changes. Datasets and the raw table are protected from
Terraform deletion. Mock tests do not prove live permissions or policies.

## Hosted app

| Item | Value |
|---|---|
| Address | <https://space-launch-atlas.onrender.com> |
| Definition | `render.yaml`: free plan, Frankfurt, Python from `.python-version`, one Gunicorn worker with four threads, health path `/healthz` |
| Deploys | Automatically after checks pass, on the branch connected in Render |
| Credentials | Secret file `bigquery-reader.json` in the Render environment group `space-launch-atlas-reader` |

The branch is chosen in Render, not in `render.yaml`. It was connected to `main` when the
app was set up; confirm it there.

### Check the app

**Tested.**

```powershell
curl.exe -s --max-time 90 https://space-launch-atlas.onrender.com/healthz
```

Expected: `ok`. This proves only that the process is up. Also open the site and check that
pages load and show the expected data date and release. A sleeping free instance can take
a while to answer. A restarted or newly deployed one has to load its data again: the next
health request, within five minutes, starts that load in the background (decision 098). A
visitor who arrives first waits for it; on 2026-12-07 that took 14.7 s. A release published
in the last four hours may not show yet: **Reload latest release** checks at once, for every
later visitor too.

### Check which version is deployed

**Tested** 2026-11-29. The app shows no code version, but Render reports each deployment to
GitHub. List recent deployments with their commit:

```powershell
gh api 'repos/RM3006/orbital-pulse/deployments?per_page=3' --jq '.[] | [.id, .sha[0:7], .created_at] | @tsv'
```

Then read the state of the newest one:

```powershell
$id = gh api 'repos/RM3006/orbital-pulse/deployments?per_page=1' --jq '.[0].id'
gh api "repos/RM3006/orbital-pulse/deployments/$id/statuses" --jq '.[0].state'
```

Expected: the newest commit matches `git rev-parse --short origin/main` (after
`git fetch origin`), and the state is `success`.

### First deployment, redeploy and rollback

**Unverified** website steps. `CHANGES`

1. First time only: in Render, create a **Blueprint** from the GitHub repository, using the
   root `render.yaml`. Do not create a second service for the same app.
2. First time only: create the environment group above and add the secret file.
3. Redeploy: open the service and choose **Manual Deploy → Deploy latest commit**. This also
   clears the app's in-memory releases.
4. Failed deploy: choose the last successful deploy and use its **rollback** control.
5. After any of these, run **Check the app**.

The free plan sleeps without traffic, can restart or suspend the service, and has monthly
limits on hours, builds and bandwidth. Stop and review rather than enabling paid features.

### Health job

The Terraform job `sla-render-keepalive` in `europe-west1` requests `/healthz` every five
minutes. Each request also loads the active release in the background if the app does not
hold it yet, and checks for a new release at most every four hours (decision 098). After a
failed background load, which Render's log shows as `Background edition load failed`, health
requests wait four hours before trying again; visitors and **Reload latest release** still
load on their own. All commands are **not run**.

`CLOUD READ`

```powershell
gcloud scheduler jobs describe sla-render-keepalive --project $env:GCP_PROJECT_ID --location europe-west1
```

`CHANGES` Pause, or resume:

```powershell
gcloud scheduler jobs pause sla-render-keepalive --project $env:GCP_PROJECT_ID --location europe-west1
```

```powershell
gcloud scheduler jobs resume sla-render-keepalive --project $env:GCP_PROJECT_ID --location europe-west1
```

A later Terraform apply can restore the running state. After resuming, confirm a new
automatic run in Cloud Logging. Adding more Scheduler jobs on the billing account needs a
new check of the free job allowance, which counts paused jobs too.

### GitHub standby

Keep it off while the health job is active. Read commands are **tested**:

```powershell
gh variable list
```

```powershell
gh run list --workflow render-keepalive.yml --limit 5
```

Expected while off: scheduled runs show `skipped`.

**Not run.** `CHANGES` To use it, set `RENDER_APP_URL` to the app address and enable it:

```powershell
gh variable set RENDER_KEEPALIVE_ENABLED --body true
```

```powershell
gh workflow run render-keepalive.yml --ref main
```

Set it back to `false` afterwards. GitHub schedules are best effort, can be delayed by
hours, and stop after 60 days without repository activity. A manual run does not prove that
scheduled runs work.

### Replace the hosted reader key

**Not run.** `CHANGES` Needs an organization administrator, because key creation is blocked
by policy.

1. Create a temporary exception that applies only to `sla-render-reader`.
2. Create one new key outside Terraform. Never put it in the repository, Terraform state,
   logs or chat.
3. In Render, replace the secret file `bigquery-reader.json`, deploy, and **Check the app**,
   including data loading.
4. Delete the old key and your local copy of the new one.
5. Remove the exception and every temporary role, and confirm that key creation is blocked
   again.

## Cloud pipeline

The Cloud Run job `sla-pipeline` runs the path from the API to the dashboard. Whether it is
deployed or scheduled is in the [Roadmap](../ROADMAP.md). Its code is tested offline; every
cloud step below is **not run** unless it says otherwise.

> `DO NOT RUN` the old job `sla-ll2-worker`. Its image ignores the one-request limit.

Each execution:

1. Takes ownership of the saved state in the `space_launch_atlas_state` dataset.
2. Collects when a refresh is due, in worker ticks of at most 8 requests each, under the
   shared limit of 15 requests per hour. It waits out a throttle for up to 25 minutes
   and stops after 6 ticks. When nothing is due it makes no request.
3. When the refresh is complete, or nothing was due, builds a candidate if the validated
   inputs differ from those last handled, and publishes it when `pipeline_publish` is on.
   The inputs include the transformation code hash, so a code change builds a new release
   even with no new data.
4. Saves the state and releases ownership. Only the current and previous copies are kept.

### When a run collects

The Scheduler job starts the pipeline every Sunday at 04:00 Paris time (03:00 UTC in winter,
02:00 UTC in summer). Starting is not collecting. The saved worker state holds
`next_action_at_utc`, and a run calls the source only when that moment has passed. Otherwise
it makes no request.

When a refresh finishes, the worker sets `next_action_at_utc` to the start of its last
collection tick plus 7 days, and the pipeline then subtracts 12 hours (`EARLY` in
`cloud_pipeline.py`). The next refresh is therefore due about 6.5 days later. A run that
starts a few minutes late still finds it due, so the weekly run never skips a week. Left
alone the cycle is stable: each Sunday run collects at about 03:01 UTC, the next refresh
is due the following Saturday afternoon, and the next Sunday run collects again. Dates below
are in UTC, in winter time.

| Run | Collects? | Next refresh due | Status |
|---|---|---|---|
| Wed 2 Dec 2026, started by hand | Yes, refresh finished 21:19:42 | Wed 9 Dec 09:19:42 | Observed |
| Sun 6 Dec | No: not due, so no source request | Unchanged, Wed 9 Dec 09:19:42 | Observed |
| Mon 7 Dec, started by hand to test the 1.0.0 image | No: not due, so no source request | Unchanged, Wed 9 Dec 09:19:42 | Observed |
| Sun 13 Dec | Yes, due since 9 Dec | About Sat 19 Dec, 15:00–16:00 | Expected |
| Sun 20 Dec | Yes | About Sat 26 Dec, afternoon | Expected |
| Sun 27 Dec | Yes | About Sat 2 Jan 2027, afternoon | Expected |

A manual execution moves the cycle. The 2 December run, started on a Wednesday, finished
a refresh only 3.5 days before the Sunday 6 December run, so that run found nothing due.
Likewise, a manual execution on Wed 9 Dec at about 10:00, once the refresh is due, would
collect and make the next refresh due about Tue 15 Dec at 22:00. Sunday 13 Dec would then
make no request, and the next collecting scheduled run would be Sunday 20 Dec. The 9 Dec
example is arithmetic, not a run. Start an execution by hand only when you accept that
shift.

A run that does not collect can still build and publish. On 6 Dec the data was the same
as on 2 Dec, but the transformation code had changed, so the run published release
`sla-release-v1-f9b94a148564fb22c4d116f2` in place of `sla-release-v1-dd2b69fcfbceebea1b9b9c40`.
A release id is a hash that includes the dbt run, so any rebuild gives a new one. Compare
`requests_total` and the dashboard's data date to tell whether new data arrived.

**Tested** 2026-12-06. `CLOUD READ` The last log line of each execution prints the worker
status, the next due time and the total source requests:

```powershell
gcloud logging read 'resource.type=cloud_run_job AND resource.labels.job_name=sla-pipeline AND jsonPayload.worker_status:*' --project $env:GCP_PROJECT_ID --freshness=7d --limit=3 --format="value(timestamp,jsonPayload.worker_status,jsonPayload.next_action_at_utc,jsonPayload.requests_total)"
```

A run that collected shows a higher `requests_total` than the run before it. A refresh that
cannot finish inside the time budget ends as a failed execution and continues at the
next run; start one by hand to continue sooner.

### Build the image

**Tested** on 2026-11-30 and 2026-12-07. `CHANGES` The script uploads an allowlist of source files to a
temporary private storage bucket, builds in Cloud Build, removes the bucket and prints the
image address. The build fails if the job cannot load or dbt cannot parse. It records the
commit only when the working tree has no uncommitted changes.

```powershell
uv run --no-sync python scripts/cloud_build_worker.py --env-file '<settings-file>'
```

Options: `--env-file` (default `.env.local`), `--tag`, `--max-wait-seconds`. If the build is
still running when the wait ends, the bucket is kept and its name is printed. To use a new
image, set `worker_image_uri` in `infra/terraform/pipeline.auto.tfvars.json` to the printed
address, then plan and apply as in [Terraform](#terraform). A `TF_VAR_worker_image_uri`
value has no effect while that file sets it. The job runs the new image from the next
execution. Once it has run successfully, delete older images so that storage stays within
the free 0.5 GiB. **Tested** 2026-12-07. `CLOUD READ` List the stored images:

```powershell
gcloud artifacts docker images list "europe-west1-docker.pkg.dev/$env:GCP_PROJECT_ID/space-launch-atlas/ll2-worker" --include-tags --format='value(tags,metadata.imageSizeBytes)'
```

`CHANGES` Delete an older image, which cannot be undone:

```powershell
gcloud artifacts docker images delete "europe-west1-docker.pkg.dev/$env:GCP_PROJECT_ID/space-launch-atlas/ll2-worker:<old-tag>" --delete-tags --quiet
```

### Deploy for the first time

The first deployment followed these steps on 2026-12-02. Its first execution stopped
because the seed copy lacked the raw manifests; step 3 now warns about that. The
[Roadmap](../ROADMAP.md) has the results.

1. Back up and verify the local data. This copies files inside the ignored `data`
   folder only; it leaves out replay audit copies and lock files, and copies the database
   without converting it. The exit code is 0 only if every file hash and every table's
   row count matches the source.

```powershell
uv run --no-sync python scripts/backup_data.py --name 'before-cloud'
```

   The copy is in `data/backups/before-cloud/`, with a `MANIFEST.json` of hashes.

2. `CHANGES` Set the variables, then plan and apply as in [Terraform](#terraform). Leave
   publication and the schedule off. Expect the state dataset, new access for the worker
   identity, the Cloud Quotas API, the daily query limit as code (`quota.tf`), and
   `sla-ll2-worker` replaced by `sla-pipeline`. **Stop at any other deletion.** The limit
   was first set by hand on 2026-11-30, and this creation has not been tried against that
   existing setting. After the apply, confirm in the console (**IAM & Admin → Quotas**,
   **Query usage per day**) that it still reads 0.03 TiB (31,457 MiB). If the apply fails
   on it, or the value differs, stop and review before any run.

```powershell
$env:TF_VAR_worker_image_uri = '<image-address>'
$env:TF_VAR_bigquery_free_tier_scope = 'single-project-confirmed'
```

   Confirm the scope only if no other project uses the billing account. Keep these values in
   an ignored `.auto.tfvars.json` file, or a later plan proposes to remove the job.

3. `CHANGES` Create the cloud state, once, from a **copy** of the backup. Seeding converts
   the database it reads, so a copy keeps both the backup and your local data at their
   old layout. It refuses to replace existing state:

```powershell
robocopy data\backups\before-cloud data\seed-work /E /XD warehouse
```

   Do not exclude files by name: every raw run has its own `manifest.json`, and the
   copy command ignores letter case. A `MANIFEST.json` copied from the backup is harmless.
   The seed command refuses data that lacks the raw evidence of its accepted records.

```powershell
uv run --no-sync python -m launch_atlas.cloud_pipeline seed --data-dir data\seed-work
```

   To make the refresh due at once, so that the test run calls the source, set
   `next_action_at_utc` in `data\seed-work\worker\state.json` to the current UTC time
   before seeding. Delete `data\seed-work` afterwards. From now on the cloud holds the
   live state: do not run the local worker.

4. `CHANGES` Run one test execution. It makes source requests (`LIVE API`) only if the
   saved worker is due:

```powershell
gcloud run jobs execute sla-pipeline --project $env:GCP_PROJECT_ID --region europe-west1 --wait
```

   With publication off, a changed input is built and validated in `scratch` only.
5. Review the log, memory use, run time and billed bytes.
6. `CHANGES` Set `TF_VAR_pipeline_publish` to `true`, apply, and execute again. Then
   [check the app](#check-the-app).
7. `CHANGES` Set `TF_VAR_enable_pipeline_schedule` to `true` and apply. The run starts
   every Sunday at 04:00 Paris time, and does nothing until a refresh is due. This uses one of
   the three free Cloud Scheduler jobs; the dashboard health job uses another.

### Operate and recover

`CLOUD READ` Show the owner and the saved generation:

```powershell
uv run --no-sync python -m launch_atlas.cloud_pipeline status
```

A run that stops without saving keeps ownership, and later runs refuse to start. First
confirm in the Cloud Run console that no execution is running, and read the log. Requests
that run made may be missing from the saved ledger, so wait one hour. Then release the
owner shown by `status` (`CHANGES`):

```powershell
uv run --no-sync python -m launch_atlas.cloud_pipeline release-owner --owner '<owner>'
```

A `blocked` worker, or a build reported as `failed` and then `held_after_failure`, is not
retried. After fixing the cause, unblock it with an empty folder to work in (`CHANGES`):

```powershell
uv run --no-sync python -m launch_atlas.cloud_pipeline resume --data-dir '<empty-folder>' --reason 'Describe what you checked and fixed'
```

An execution ends with exit code 1, and shows as failed, when publication is `failed`,
`held_after_failure` or `deferred`, or when the refresh is unfinished or blocked. With the
[failure alert](#failure-alert) on, such an execution sends you an email.

`scripts/verify_source.py` is the one-time first source check. **Do not run it again**: it
calls the live API outside the shared request ledger.

## Billing and spending limits

The billing account is paid. Use above a free allowance is charged.

### BigQuery daily query limit

The project has a custom quota of 31,457 MiB (0.03 TiB) of queries per day. It was first
set through the API and read back on 2026-11-30, and is declared in `quota.tf`
(`bigquery_daily_query_limit_mib`). The Terraform declaration was applied and read back
on 2026-12-02. It resets at midnight Pacific time. When it is reached, queries fail,
including a dashboard load after a restart. Google calls custom quotas approximate, and they cover query use only. To view or change it
(**unverified** website steps), open **IAM & Admin → Quotas**, filter on the BigQuery API
and select **Query usage per day**. See
[custom query quotas](https://docs.cloud.google.com/bigquery/docs/custom-quotas).

### Budget alert

The billing account has a budget named "€5 Monthly Budget Alert", found on 2026-12-02
through the Billing Budget API: €5 a month for the whole billing account, calendar months,
credits included, with emails at 50%, 90%, 100% and 150% of actual spend (€2.50, €4.50, €5
and €7.50). Emails go to the billing account's administrators and users by default; delivery
was not tested. A budget only alerts: it does not stop spending, and Google's cost data can
lag by hours.

`budget.tf` can manage it as code. It is off by default. The budget made by hand must be
imported first, or a second one would be created. `CLOUD READ` Find its ID (the Billing
Budget API was switched on, and is declared in `budget.tf`):

```powershell
gcloud billing budgets list --billing-account '<account-id>'
```

`CHANGES` Import it, then plan. A plan that shows no change to the budget means the code
matches; read any change before applying it:

```powershell
$env:TF_VAR_enable_budget_alert = 'true'
```

```powershell
$env:TF_VAR_billing_account_id = '<account-id>'
```

```powershell
terraform -chdir=infra/terraform import 'google_billing_budget.monthly[0]' 'billingAccounts/<account-id>/budgets/<budget-id>'
```

### Failure alert

`monitoring.tf` declares two Cloud Monitoring alert policies, off by default. Both email you:

- **Execution failed:** a pipeline execution ended failed: a timeout, a crash, or exit code 1
  because publication was held, the worker was blocked, or a refresh was unfinished.
- **Scheduler error:** the scheduler job logged an error, so nothing started. This needs
  the schedule to be on.

They do not tell you that a run succeeded, and they cannot notice a week in which nothing
logged anything. Keep your address out of Git: set it only in the environment or an ignored
`.auto.tfvars.json` file.

`CHANGES` Enable them, then plan and apply as in [Terraform](#terraform). Expect the
Monitoring setting, an email channel and one or two alert policies:

```powershell
$env:TF_VAR_enable_failure_alert = 'true'
```

```powershell
$env:TF_VAR_notification_email = '<your-address>'
```

Cloud Monitoring has no test button for a channel, so make an execution fail on purpose.
Starting the job with a nonsense argument in place of its normal command stops it at
once: the pipeline code never starts, so no saved state is read or changed. This was
**tested** on 2026-12-03 through the Cloud Run API with an `args` override: the execution
failed after 41 seconds, wrote no log lines, left the saved state unchanged, and the
incident opened about five minutes later. The equivalent with gcloud is not tested; check
its flag with `--help`:

```powershell
gcloud run jobs execute sla-pipeline --project $env:GCP_PROJECT_ID --region europe-west1 --args=--deliberate-failure-test --wait
```

Expect the email within about ten minutes after the failure; the incident closes by
itself after a day. The scheduler-error alert has no safe way to be triggered and is untested.

## Git and releases of code

Merging into the branch Render watches can redeploy the public app once checks pass.

`main` is protected (decision 094): changes reach it only through a pull request whose three
CI checks pass, `Python 3.12 / ubuntu-latest`, `Python 3.12 / windows-latest` and
`Terraform format, validation and tests`. No review approval is required. The rule applies
to administrators too, and force pushes and deleting `main` are blocked. `CLOUD READ` View
the rule, **tested** 2026-12-06:

```powershell
gh api repos/RM3006/orbital-pulse/branches/main/protection --jq '{checks: [.required_status_checks.checks[].context], admins: .enforce_admins.enabled}'
```

**Tested** on 2026-11-28 and 2026-11-29, with real names and numbers in place of the
placeholders.

### Private commit email

Set it once in each new clone, before the first commit, so that commits do not carry a
personal address. GitHub shows your private address under **Settings → Emails**. Also turn
on **Keep my email addresses private** there, so that merges made on GitHub use it
(**unverified** website step).

```powershell
git config --local user.email '<private-address>@users.noreply.github.com'
```

```powershell
git config user.email
```

Expected: the private address.

### Branch and commit

Start a branch from the latest `main`:

```powershell
git fetch origin
```

```powershell
git switch -c '<type>/<short-name>' origin/main --no-track
```

Review changes, then commit with a [conventional message](https://www.conventionalcommits.org/)
such as `feat:`, `fix:`, `docs:` or `chore:`:

```powershell
git status
```

```powershell
git add '<files>'
```

```powershell
git commit -m 'docs: describe the change'
```

### Close the work before merging

In Claude Code, type `/finish-step` on the work branch, before merging. It runs the checks
and updates the documents. Commit those updates with the work, so that they reach `main` in
the same pull request. If the work is already merged, it asks which merge to review, and
the updates need their own pull request. This form of the skill is **not run** yet; its Git
commands were **tested** on 2026-11-29.

### Pull request and merge

`CHANGES` The repository is public:

```powershell
git push -u origin '<type>/<short-name>'
```

```powershell
gh pr create --base main --title 'docs: describe the change' --body-file '<description-file.md>'
```

A pull request shows **six checks**: Linux, Windows and the Terraform job, once for the push
and once for the pull request. The second three can start after the first three have passed,
so wait until all six pass:

```powershell
gh pr view '<number>' --json mergeStateStatus,statusCheckRollup
```

Expected: six checks with conclusion `SUCCESS`, and `mergeStateStatus` `CLEAN`.

`CHANGES` Merging updates `main` and can redeploy the app. `--match-head-commit` refuses the
merge if the branch changed after you reviewed it:

```powershell
gh pr merge '<number>' --merge --match-head-commit '<full-commit-id>'
```

Afterwards, run [Check the app](#check-the-app) and
[Check which version is deployed](#check-which-version-is-deployed).

Never commit credentials, `.env.local`, raw data, state, Terraform state or variable files.

### Tag a code release

A code release is a Git tag `v<version>` with a GitHub release page, on the commit that
merges that version into `main` (decision 099). In the release pull request, change the
version together in `pyproject.toml`, the `space-launch-atlas` entry of `uv.lock`,
`pipelines/launch_atlas/__init__.py`, and the default User-Agent in
`pipelines/launch_atlas/config.py`, `.env.example` and `tests/test_privacy.py`. Then check
that the lock file still matches, **tested** 2026-12-07:

```powershell
uv lock --check --offline
```

Expected: `Resolved <n> packages`, with no error. A changed `pyproject.toml` or `uv.lock`
changes the transformation code hash, so the first run of an image built from it builds a
new data release even with no new data.

After the merge, find the merge commit:

```powershell
git fetch origin
```

```powershell
git log origin/main -1 --format='%H %s'
```

`CHANGES` Create the tag and the public release page in one step. GitHub makes the tag, so it
carries no local name or email. **Tested** 2026-12-07 for `v1.0.0`:

```powershell
gh release create 'v<version>' --target '<full-commit-id>' --title 'Orbital Pulse <version>' --notes-file '<notes-file.md>'
```

Check that the tag points at the merge commit:

```powershell
git ls-remote --tags origin 'v<version>'
```

Expected: the full merge commit id, then `refs/tags/v<version>`.

## Pipeline map

[`docs/pipeline-map.html`](pipeline-map.html) is built from the files in
[`docs/pipeline-map/`](pipeline-map/README.md). Edit only `map.json`; its format is in
[`map-format.md`](pipeline-map/map-format.md). When the run changes, check the map against the
code, edit `map.json`, set `checked` to today's date, then rebuild and check the page.

GitHub Pages publishes the `docs/` folder of `main` (decision 095), so a merged page appears
at <https://rm3006.github.io/orbital-pulse/pipeline-map.html> a few minutes later. Other files in `docs/` are published too. `CLOUD READ` Check
the site, **tested** 2026-12-06:

```powershell
gh api repos/RM3006/orbital-pulse/pages --jq '.status, .source.branch, .source.path'
```

Expected: `built`, `main` and `/docs`.

Rebuild the page, **tested** 2026-12-06:

```powershell
uv run --no-sync python docs/pipeline-map/build.py docs/pipeline-map/map.json docs/pipeline-map.html
```

Expected: `Wrote docs\pipeline-map.html` with the number of boxes and lines. If `map.json` has
a problem, it lists every problem and writes nothing.

Check the page in Microsoft Edge, **tested** 2026-12-06. It opens every box, selects every
line, tries both views, a link to a box, the phone layout and print, and saves screenshots and
a PDF in the output folder:

```powershell
uv run --no-sync python docs/pipeline-map/check.py docs/pipeline-map.html --shots data/map-check
```

Expected: `All checks passed.` Then look at the screenshots for lines or outlines that cross
boxes or labels.

## Data folder

| Path under `data/` | Content |
|---|---|
| `raw/ll2/<run-id>/` | `manifest.json` and immutable `response-*.json.gz` files |
| `state/launch_atlas.sqlite` | Current records, history, plans and conflicts. Record text is compressed and kept once |
| `quota.json` | Shared request ledger and wait times |
| `exports/generations/`, `exports/active.json` | Parquet exports and the pointer to the last valid one |
| `normalized/<run-id>/` | Output of one replayed run |
| `snapshots/` | Input snapshots |
| `backups/<name>/` | Verified copies made by `scripts/backup_data.py`, with a `MANIFEST.json` |
| `worker/` | Worker state, stop marker, batch results, audits and lock |
| `warehouse/` | Prepared files, load plans, run records and schedule logs |
| `.writer.lock` | Lock held while something writes the data folder |

**Never delete raw runs, the SQLite state or the quota ledger to fix a problem.** Nothing
is removed automatically; check free disk space before large collections. Keep these
together if you move the data folder, and back them up.

## Troubleshooting and recovery

| Symptom | What to do |
|---|---|
| `Data directory is locked` | Find the process ID in `data/.writer.lock` (command below). Only if that process no longer runs, delete this one file |
| Worker `blocked` | Read `failure` in `worker/state.json`, the last batch and its raw run. Fix the cause, then `worker-resume` |
| `quota_stopped`, `throttled`, `retry_wait` | Wait for the saved time, then resume. Do not delete the ledger |
| `Three consecutive failed attempts` | Check the saved responses and the source, then `worker-resume` with a reason |
| Validation or parser failure | Fix the code, then `replay` from saved raw data |
| Passes disagree, or conflicts exist | Inspect the records. Use `plan-reconcile` for history passes; conflicts block publication |
| Warehouse run fails | Read `failure.json` and `logs/dbt.log` in the run folder. The active release is unchanged. Fix, then run again |
| Dashboard cannot load data | Check the sign-in, impersonation permission, reader roles and network. There is no fallback to your own account or sample data |
| A dashboard page stops responding to its filters | It was opened before the two newest releases, the only ones the app keeps in memory. Choose **Reload latest release** |
| Pyright or tests report missing packages | Run **Install packages** with both groups |
| `Existing task belongs to a different checkout` | See [Fix the old Windows task registrations](#fix-the-old-windows-task-registrations) |
| Terraform plan shows unexpected deletions | Stop. Set the missing variables |
| Cloud pipeline reports that the state is owned, held or deferred | See [Operate and recover](#operate-and-recover) |
| Google Cloud commands hang on one PC | A broken IPv6 route can cause this; test the connection over IPv4 |
| Dagster hangs on Windows in a restricted shell | Use a normal terminal; the sandbox may block local sockets. Do not weaken Windows security |

Check whether a lock owner still runs:

```powershell
$lockPid = Get-Content data\.writer.lock; Get-Process -Id $lockPid -ErrorAction SilentlyContinue
```

No output means that the process has ended.
