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
| `CLOUD READ` | Calls Google Cloud with your credentials; queries use the free allowance |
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
12. [Cloud Run worker test](#cloud-run-worker-test)
13. [Git and releases of code](#git-and-releases-of-code)
14. [Data folder](#data-folder)
15. [Troubleshooting and recovery](#troubleshooting-and-recovery)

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
| `BIGQUERY_FREE_TIER_SCOPE` | Scheduled publication, checkpoint test | Set `single-project-confirmed` only after confirming that no other project uses this BigQuery billing account |
| `DBT_TARGET_DATASET` | Standalone dbt | Default dataset |
| `ATLAS_PROJECT_ID`, `ATLAS_READER_SERVICE_ACCOUNT` | Dashboard | Optional overrides |

Other variables read by the code: `ATLAS_AUTH_MODE` (`local` or `hosted`),
`GOOGLE_APPLICATION_CREDENTIALS` and `CLOUDSDK_CONFIG` (credential location);
`RUN_BIGQUERY_INTEGRATION` (opt-in cloud tests). The dbt project and profile read
`DBT_SOURCE_DATASET`, `DBT_STAGING_DATASET`, `DBT_CORE_DATASET`, `DBT_MARTS_DATASET`,
`DBT_TARGET_DATASET` and `DBT_MAXIMUM_BYTES_BILLED`; the warehouse runner sets them itself.
`scripts/run_cloud_worker_once.py` also reads `DBT_SOURCE_DATASET` to find the dataset
prefix. The Cloud Run container reads `CHECKPOINT_PROOF_ID`, `WORKER_MAX_REQUESTS` and
`BIGQUERY_DATASET_PREFIX`.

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

Expected: a connecting message, then five pages. **Reload latest release** checks for a new
release. It never refreshes source data or the warehouse. Check the process only:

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

Files are in `infra/terraform/`. State is a **local, ignored file**: back it up securely.
Do not add a Cloud Storage backend.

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
| `worker_image_uri` | Empty | Cloud Run job; empty means no job |
| `enable_data_studio_service_account` | Off | Optional Data Studio identity; needs a managed organization |

On the operator PC, ignored files keep three flags set: `app-reader.auto.tfvars.json`,
`render-reader.auto.tfvars.json` and `render-keepalive.auto.tfvars.json`. **No such file
sets `worker_image_uri`**, so supply it. Read the current image from local state
(**tested**):

```powershell
terraform -chdir=infra/terraform state show 'google_cloud_run_v2_job.worker[0]' | Select-String '\simage\s+='
```

```powershell
$env:TF_VAR_worker_image_uri = '<image-from-the-line-above>'
```

`infra/terraform/terraform.tfvars.example` shows the basic values; Terraform does not load
it automatically.

### Operator permissions

Your signed-in account must be allowed to enable APIs, manage service accounts, manage
BigQuery datasets and their access, and grant project roles. Typical broad roles are
Service Usage Admin, Service Account Admin, BigQuery Admin and Project IAM Admin; a narrower
custom role is better. Terraform does not grant these to you.

### Initialize, plan and apply

All steps here are **not run** in this review. Load the cloud settings first.

`DOWNLOADS` when providers are not installed:

```powershell
terraform -chdir=infra/terraform init -backend=false -input=false
```

Only for a new checkout adopting datasets that already exist (`CHANGES` local state), import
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
a while to answer. A newly deployed one has to load its data again; on 2026-11-29 the first
page took more than 10 seconds.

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
minutes. All commands are **not run**.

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

## Cloud Run worker test

> `DO NOT RUN` the existing job until a new image is deployed. The last recorded image
> ignores the one-request limit. The code is fixed, but no newer image is recorded.

This is a test of a hosted worker, not a schedule. It has no durable state. All steps are
**not run**.

1. `CHANGES` Build an image. The script uses a temporary private storage bucket for the
   source and prints the new image address:

```powershell
uv run --no-sync python scripts/cloud_build_worker.py
```

Options: `--env-file`, `--tag`, `--max-wait-seconds`. If the build is still running when the
wait ends, the bucket is kept and its name is printed.

2. `CHANGES` Set `TF_VAR_worker_image_uri` to the new address, then plan and apply as in
   [Terraform](#terraform).
3. `LIVE API` `CHANGES` Run one execution with a one-request limit. The local worker must be
   waiting for its weekly refresh with a passed history audit. Find the job's current
   execution count in the Cloud Run console and pass it; the script refuses to start if it
   differs:

```powershell
uv run --no-sync python scripts/run_cloud_worker_once.py --confirm-live-ll2 --max-requests 1 --expect-requests 1 --expected-execution-count '<current-count>'
```

Expected: `"status": "verified"` with matching raw rows and checksums. Other options:
`--env-file`, `--job`, `--data-dir`, `--max-wait-seconds`. The run uses a copy of the local
state and does not update your local data. After a failure, keep the temporary tables for
review (they expire after two hours), count any requests it made against the hourly limit,
and do not retry blindly.

`scripts/verify_source.py` is the one-time first source check. **Do not run it again**: it
calls the live API outside the shared request ledger.

## Git and releases of code

Merging into the branch Render watches can redeploy the public app once checks pass.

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

A pull request shows **four checks**: Linux and Windows, once for the push and once for the
pull request. The second pair can start after the first has passed, so wait until all four
pass:

```powershell
gh pr view '<number>' --json mergeStateStatus,statusCheckRollup
```

Expected: four checks with conclusion `SUCCESS`, and `mergeStateStatus` `CLEAN`.

`CHANGES` Merging updates `main` and can redeploy the app. `--match-head-commit` refuses the
merge if the branch changed after you reviewed it:

```powershell
gh pr merge '<number>' --merge --match-head-commit '<full-commit-id>'
```

Afterwards, run [Check the app](#check-the-app) and
[Check which version is deployed](#check-which-version-is-deployed).

Never commit credentials, `.env.local`, raw data, state, Terraform state or variable files.

## Data folder

| Path under `data/` | Content |
|---|---|
| `raw/ll2/<run-id>/` | `manifest.json` and immutable `response-*.json.gz` files |
| `state/launch_atlas.sqlite` | Current records, history, plans and conflicts |
| `quota.json` | Shared request ledger and wait times |
| `exports/generations/`, `exports/active.json` | Parquet exports and the pointer to the last valid one |
| `normalized/<run-id>/` | Output of one replayed run |
| `snapshots/` | Input snapshots |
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
| Dashboard asks for a restart | It holds eight releases; restart it |
| Pyright or tests report missing packages | Run **Install packages** with both groups |
| `Existing task belongs to a different checkout` | See [Fix the old Windows task registrations](#fix-the-old-windows-task-registrations) |
| Terraform plan shows unexpected deletions | Stop. Set the missing variables |
| Dagster hangs on Windows in a restricted shell | Use a normal terminal; the sandbox may block local sockets. Do not weaken Windows security |

Check whether a lock owner still runs:

```powershell
$lockPid = Get-Content data\.writer.lock; Get-Process -Id $lockPid -ErrorAction SilentlyContinue
```

No output means that the process has ended.
