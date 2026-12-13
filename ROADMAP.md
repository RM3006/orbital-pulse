# Roadmap

Last updated: 2026-12-13.

This is the only place for current status and next actions. Earlier dated run reports are in
Git history: `git show dcf762f:ROADMAP.md`.

## Steps

| Step | Deliverable | Status |
|---|---|---|
| 0 | Check the source, its terms, response shapes and limits | Complete |
| 1 | Local pipeline, tests and CI | Complete |
| 2 | Full history and observed changes | Complete. Backfill 1957–2026 and full raw replay audit passed |
| 3 | BigQuery warehouse and safe reporting releases | Complete. A production release is active |
| 4 | Operating schedule | Complete. The cloud pipeline runs weekly (Sunday 04:00 Paris time), with failure alerts and a budget alert. The first scheduled refresh, on 2026-12-13, ran cleanly in one execution |
| 5 | Dashboard and portfolio | Complete. The app is public |
| 6 | Satellite and spacecraft detail (release 2) | Planned, not started, no date |

Steps 0 to 5 deliver release 1; Step 6 is release 2. **V1 is validated and closed
(2026-12-13, decision 100):** the first scheduled refresh ran from the source to the
dashboard without help. Release 1 is code version 1.0.0, tagged `v1.0.0` and published as a
[GitHub release](https://github.com/RM3006/orbital-pulse/releases/tag/v1.0.0) on 2026-12-07,
before Step 4 closed (decision 099). The run that validated V1 used the image built from
that tag.

Maintenance outside the numbered Steps: the Claude Code setup and the documentation
cleanup are complete and were merged into `main` on 2026-11-29. The interactive
[pipeline map](https://rm3006.github.io/orbital-pulse/pipeline-map.html) of the weekly run, built from `docs/pipeline-map/`, was
added on 2026-12-06 (decision 092). GitHub Pages publishes it from `main`, and the README
links it (decision 095). The dashboard's first page was made faster on 2026-12-06 (decision
097, pull request #14): each release's pages are built once, the active release is checked
at most every four hours, and the data request no longer waits for a startup timer. Checked
live on 2026-12-07: the server's first answer took 0.2 s instead of 1.3–2.0 s, and a
first-time visitor saw the page text after about 0.8 s. On 2026-12-07 the five-minute health
request was made to load the active release in the background (decision 098, pull request
#16), so a visitor after a restart, a redeploy or a new release no longer waits 11–15 s for
it. Checked live the same day, on the first visit after the redeploy and the next health
request: the data answer took 0.2 s instead of 11.3 s, and the page text appeared after
3.6 s instead of 14.7 s. Most of the 3.6 s was the first page request to the new server.

## Current state

"Checked" means verified on the date shown. "Recorded" means taken from local run files or
earlier records and not checked again against the live service.

| Item | State | Basis |
|---|---|---|
| Billing | Paid account, upgraded 2026-11-30. Billing is enabled and this is the only linked project. The console's paid-account label was not seen | Upgrade reported by the owner; billing link checked 2026-11-30 |
| Budget alert | "€5 Monthly Budget Alert" exists: €5 a month for the whole billing account, emails at 50%, 90%, 100% and 150% of actual spend, to the billing administrators by default. Delivery was not tested. It was imported into Terraform (`budget.tf`) on 2026-12-03, and a plan showed no changes | Read through the Billing Budget API 2026-12-02 |
| Failure alert | Applied: an email channel, an execution-failed policy and a scheduler-error policy. A deliberate failure on 2026-12-03 (20:50 UTC) opened the execution-failed incident at 20:55 UTC. The owner confirmed that the email arrived. The scheduler-error policy is untested | Run and checked 2026-12-03 |
| BigQuery use | 0.86 GiB stored on 2026-12-13, of the 10 GiB free. That morning's run billed 2.26 GiB of queries, about 7% of the daily limit. November billed about 49 GiB | Storage and run checked 2026-12-13; November checked 2026-12-02 |
| BigQuery daily query limit | 31,457 MiB (0.03 TiB) per project per day. Applied through Terraform (`quota.tf`) on 2026-12-02 and read back in both Google views | Checked 2026-12-02 |
| Cloud pipeline | Deployed with Terraform on 2026-12-02: job `sla-pipeline` (1 CPU, 4 GiB, 1-hour limit, no retries, publication on), the state dataset and the worker identity's access. The old job `sla-ll2-worker` was removed. The weekly schedule, Sunday 04:00 Paris time, is enabled; its first run was 2026-12-06, its first refresh 2026-12-13, and the next run is 2026-12-20 03:00 UTC. The job's image was changed to the one built from the `v1.0.0` commit on 2026-12-07, and a plan without overrides then showed no changes | Schedule checked 2026-12-13; plan checked 2026-12-07 |
| First cloud runs | Execution 1 made 7 live API requests, archived them and saved the state, then stopped: the seed copy lacked every raw `manifest.json`, because the copy command skipped files by name. The state was repaired from the backup. Execution 2 finished the refresh, loaded 11 tables, ran dbt (108 tests passed), validated, retained and published in 6 minutes | Run and checked 2026-12-02 |
| First scheduled run | Execution `sla-pipeline-svh9h`, 2026-12-06 03:00–03:05 UTC, succeeded. No refresh was due, so it made no source request (`requests_total` stayed at 220). It rebuilt the 2 December data with the new code, then retained and published a release | Execution, log and active release checked 2026-12-06 |
| Release 1.0.0 test run | Execution `sla-pipeline-vrjkr`, started by hand on 2026-12-07 12:48–12:54 UTC with the 1.0.0 image, succeeded. No refresh was due, so it made no source request (`requests_total` stayed at 220) and the next refresh stayed due 2026-12-09 09:19 UTC. It rebuilt the 2 December data with the 1.0.0 code, then retained and published a release | Execution, log and dashboard checked 2026-12-07 |
| First scheduled refresh (V1 validation) | Execution `sla-pipeline-rbnf7`, 2026-12-13 03:00–03:08 UTC, succeeded. All three source queries completed in 8 requests: 7 answered with HTTP 200, and the first one timed out after 45 s and succeeded on its retry (`requests_total` 220 → 228). It built, passed 108 dbt tests and published a release. No BigQuery job failed. Peak memory was about 17% of 4 GiB and peak CPU about 61% | Execution, log, saved state, release and metrics checked 2026-12-13 |
| Production release | `sla-release-v1-b18a6b5d65a0d18bcfc4a9f4`, published 2026-12-13 03:07 UTC by the scheduled run, from data collected that morning (108 dbt tests). Earlier releases are retained. A rollback has not been tried | Active pointer and release manifest read 2026-12-13 |
| Data cut | Refreshed by the scheduled run on 2026-12-13, as of 03:01 UTC. The next refresh is due 2026-12-19 15:01 UTC, so the run of Sunday 20 December should collect | Saved worker state read 2026-12-13 |
| Public app | Showed "Data as of 13 Dec 2026" and the new release on the first visit, without **Reload latest release**. The Overview and Upcoming & coverage pages loaded with no browser console errors; the other three pages were not opened. Render runs `58b29e0`, and `/healthz` answers `ok` | Checked 2026-12-13 |
| Saved state and archive | Hosted state is unowned at completed slot 3, with two saved copies of about 89 MiB. The raw-response archive has 343 rows | Checked 2026-12-13 |
| Local data and backup | Local data is at revision 223, schema 4, and now behind the cloud: keep it as a spare. `data/backups/2026-12-02-before-cloud/` holds 879 MiB; its files and database match the source (checked 2026-12-02) | Checked 2026-12-02 |
| Pipeline image | The job runs `ll2-worker:pipeline-20261207-1153` (256 MB), built in Cloud Build from `main` at `927d1b1`, the `v1.0.0` commit (the merge of pull request #18). The image records that commit as `SOURCE_COMMIT`, and the job now sends the `OrbitalPulse/1.0` User-Agent. `pipeline.auto.tfvars.json` names it. It is the only image stored: the previous one, `pipeline-20261204-1613`, was deleted on 2026-12-07 after the new one ran successfully. Google may still report the old total until it clears deleted layers | Image list checked 2026-12-13; the rest 2026-12-07 |
| Terraform state | In the versioned bucket `<project-id>-terraform-state` (`europe-west1`, public access blocked, 10 older versions kept), moved there on 2026-12-06 (decision 093). A plan right after the move showed no changes. The local state file is now empty; its last content stays in the local backup file as a spare | Checked 2026-12-06 |
| Cloud Scheduler | Two jobs, both enabled: the dashboard health request and the weekly pipeline run | Checked 2026-12-13 |
| GitHub | `927d1b1`, the merge of pull request #18, is tagged `v1.0.0`, and its GitHub release is the latest. Pull requests #19 and #20 (documents only) took `main` to `58b29e0`. `main` is protected (decision 094). GitHub Pages serves `docs/` from `main`. The About box links the live app | Tag, release, protection and Pages checked 2026-12-13; About box 2026-12-06 |
| CI Terraform job | In `ci.yml`: format, validation and 17 mocked tests on Linux, with no settings file or credentials. Every step passed on GitHub in pull request #9, and in a clean local copy | Checked 2026-12-04 |
| Windows tasks `OrbitalPulse-LL2` and `OrbitalPulse-Warehouse` | Disabled. The cloud job replaces them | Checked 2026-12-13 |
| Local checks | Ruff, Pyright and 196 offline tests pass; 3 cloud or live tests are excluded. Terraform format, validation and 17 mocked tests passed on 2026-12-06, with the operator's settings file present | Python checks checked 2026-12-13; Terraform checked 2026-12-06 |
| Claude Code safety rules | Claude Code refused to read a test secret file and asked before a push and a merge; the other ask-first rules were not tried one by one | Secret block checked 2026-11-28; prompts confirmed by the owner 2026-11-29 |

The upcoming view covers 90 days from the data cut. It becomes less useful until a new
release is published.

## After V1

No further work is planned on release 1. The weekly pipeline and the dashboard keep running
on their own. A failed run sends an email; start with
[Operate and recover](docs/operations.md#operate-and-recover).

### Not checked in V1

V1 was closed without these checks (decision 100):

- A release rollback has never been tried on the production release. The command is in
  [Roll back](docs/operations.md#roll-back).
- The scheduler-error alert has never been triggered.
- The hosted app has not been watched over 24 hours or more: health job, memory use,
  restarts and renewal of the reader's access token.
- Delivery of the budget alert email has not been tested.
- The billing console's paid-account label has not been seen.

### Open risks

- Cloud Run uses shared outgoing addresses. Launch Library 2 may count other users'
  requests against the same hourly allowance. The worker waits when it is throttled.
- The failure alert emails about five minutes after a failed execution. It cannot notice
  a week in which nothing logged anything, and its scheduler-error half is untested.
- The daily query limit is approximate and covers BigQuery queries only. The hosted reader
  key can still use it up, which would stop dashboard data loads until it resets.

### Ideas, not scheduled

- Extract the general parts of the AI setup into a starter template for other projects.
- Link the [pipeline map](https://rm3006.github.io/orbital-pulse/pipeline-map.html) from the
  dashboard. The README links it already.

### Step 6

Evaluate GCAT, review identifier matches and unmatched cases, measure payload, count and
mass coverage, then model, test and visualize satellite and spacecraft details. Add
CelesTrak or ESA DISCOS only for a defined question.

### To review

- Orbital classification reads the orbit name only; it does not check which query returned
  a record. See the [definition](models/marts/docs.md). Checked on 2026-11-28 at revision
  220: all 6,908 counted attempts had also been returned by an orbital-only query, so the
  current total is unaffected. Decide whether this is intended.
- Dashboard launch names come from a snapshot source table instead of a retained release
  relation.
- Old per-snapshot source tables are never deleted; watch BigQuery storage. At about
  31 MiB per weekly refresh, the 10 GiB allowance would last several years.

The earlier private Data Studio reports are prototypes and are not part of the product.
