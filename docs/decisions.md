# Decisions

The project's record of choices and their reasons. Current status is in the
[roadmap](../ROADMAP.md).

Each entry gives what was chosen, why, and what was rejected. A dash means no reason was
recorded at the time. When a newer decision replaces an older one, the older ID moves to
[Replaced and historical entries](#replaced-and-historical-entries).

Decisions 001–076 were made from 2026-11-01 to 2026-11-23. Their earlier full wording,
including dated run evidence, is in Git: `git show dcf762f:docs/decisions.md`.

## Product and scope

| ID | Decision | Why | Rejected |
|---|---|---|---|
| 001 | Keep the folder name `orbital-pulse`; the package is `space-launch-atlas` / `launch_atlas` | — | — |
| 009 | MIT for project code; attribute The Space Devs data separately | Source data and images have their own terms; images are not rendered | — |
| 096 | Rename the project's visible name to Orbital Pulse: the dashboard, documents, pipeline map, licence holder and the User-Agent sent to Launch Library 2. Code, cloud and dated-evidence names keep `space-launch-atlas`, `space_launch_atlas`, `launch_atlas` and `sla-`; this replaces the licence holder named in 081 (2026-12-06) | Owner's request. BigQuery datasets and the Render address cannot be renamed, only recreated, and stored release IDs contain `sla-` | Renaming code and cloud names too |
| 023 | Satellite and spacecraft detail belongs to release 2 | It needs reviewed identifier and source coverage | — |
| 024 | Call delivery milestones "Step" | Chosen with a consolidation into fewer documents; document layout is now decision 078 | Separate execution plans and guides |
| 038 | Publish the code in the public `RM3006/orbital-pulse` repository | Owner's request | — |
| 081 | Keep the owner's name, personal email and credentials out of project files and source requests; the licence names "Space Launch Atlas contributors" (2026-11-28) | Owner's requirement; the repository is public | — |
| 099 | Release 1 is code version 1.0.0: the package version, the `OrbitalPulse/1.0` User-Agent, and a `v1.0.0` Git tag with a GitHub release on the commit that merges this version into `main`. Tags follow `vMAJOR.MINOR.PATCH`. The pipeline image is rebuilt from that commit and tested by one manual run before the refresh falls due on 9 December. Release 1 is published before the first scheduled refresh on 13 December, so Step 4 stays open until that run (2026-12-07) | Owner's choice to release now. If that run fails, the release checks keep the last good data release active, and the fix becomes 1.0.1. The job's image predated the rename; a run before the refresh is due makes no source request and does not move the weekly refresh. The `v1` in data release IDs (`sla-release-v1-…`) is the ID format, not the code version | Waiting for the 13 December run before releasing; keeping the 4 December image for that run |
| 100 | V1 is validated and closed: the first scheduled refresh, on 13 December, ran cleanly in one execution. The weekly pipeline and the dashboard keep running. Release 2 stays planned, with no date. The `v1.0.0` tag and its GitHub release remain the V1 release. The checks never run are listed in the roadmap as not checked (2026-12-13) | Owner's decision. The validating run used the image built from the `v1.0.0` commit, so a new version would record no code change | A `v1.0.1` tag for documents only; trying a rollback before closing; dropping release 2 |

## Source and data rules

| ID | Decision | Why | Rejected |
|---|---|---|---|
| 002 | Use the production Launch Library 2 API 2.3.0 with detailed, orbital-filtered pages | Live responses showed that normal mode omits hardware flights and structured payloads | Normal mode; development host |
| 006 | At most 8 requests per invocation and 15 per rolling hour; retries count | Leaves room for other users of the same IP address; a `429` wait is saved | Long in-process waits |
| 011 | Leave unknown mission or orbit scope out of orbital attempts, but keep every record | The orbital filter alone returned suborbital HASTE flights with no mission. This can undercount real attempts | Trusting the source filter; guessing from names |
| 012 | Keep content hashes separate from response checksums | Checksums cover every byte; content hashes ignore media, counters and update-time-only changes | — |
| 016 | Turn supported date precision into half-open UTC intervals; select upcoming launches by overlap | A coarse date is a window. Unsupported precision stays visible as coverage | Inventing an interval or an exact time |
| 018 | Include suborbital records in bounded correction queries | The orbital filter can hide a change of scope | — |
| 040 | Keep hardware, landing and schedule grains and coverage separate in SQL | Prevents repeated rows from multiplying counts; refining a schedule is not a delay | A combined score |
| 046 | Report "stage field supplied" separately from "stage flights recorded" | An empty stage list still counts as a supplied field | — |

## Local pipeline

| ID | Decision | Why | Rejected |
|---|---|---|---|
| 003 | Python 3.12, uv, httpx, Pydantic, Polars; Ruff, Pyright, pytest | The locked set was installed and tested on Windows | — |
| 004 | Add `tzdata` on Windows only | Windows has no system time-zone database, and timestamp export failed | — |
| 005 | An `argparse` CLI with files per run | The first user is a reproducible ingestion command | An application server |
| 010 | CI on Windows and Linux with pinned actions and uv, installing the optional groups | Type checks failed when the optional packages were missing (includes former 039) | — |
| 013 | Put pytest temporary files in `.pytest-tmp` | A fresh checkout had no parent folder for the earlier location | — |
| 014 | SQLite for state across runs; raw evidence in files; Parquet derived from state | One transaction covers records, history and cursors without another service | — |
| 015 | Store content versions, sightings and observation events separately | Keeps a history that returns to earlier content | — |
| 017 | Save query windows before requests: 30 days recent, 90 days upcoming, 48-hour correction overlap, two history passes, dense years split by month | A resumed plan cannot drift | — |
| 019 | Rebuild state from complete live runs only, unless an offline import is named | A demo import must not silently change accepted state | — |
| 020 | Write numbered Parquet folders and move the pointer only after checks | A failed export must not replace the last good one | — |
| 025 | Give each observation event a stable, versioned key | The same launch can return to earlier content | Using the launch ID as the event key |
| 026 | Pin warehouse inputs in an unchangeable local snapshot before loading | A load must refer to verified inputs | — |
| 084 | Keep each accepted record text once, compressed, in SQLite (schema 5). Unchanged and stale sightings keep their content hash and raw page reference; the current record is read from its latest event (2026-11-30) | The saved state had room for about 13 weekly runs. On a copy of the real data the database went from 602 to 53 MiB, with identical exports and an identical raw replay | A larger size limit; rebuilding from raw data on each run, which does not restore plans, cursors or the request ledger |

## Warehouse and releases

| ID | Decision | Why | Rejected |
|---|---|---|---|
| 027 | Keep warehouse libraries in an optional group; keep dbt Core below 1.12 | Version 1.12 selected an experimental parser whose build failed certificate checks | Weakening TLS checks |
| 035 | Keep raw files local and load prepared Parquet straight into BigQuery | The owner chose local retention | Cloud Storage |
| 041 | Keep Dagster | A Windows stall was traced to a sandbox blocking local sockets, not to Dagster | — |
| 042 | Copy reporting rows into retained tables before switching the active release | Allows safe publication and rollback; BigQuery transactions cannot create permanent tables | Rebuilding from changeable data |
| 043 | Cap pipeline queries at 100 MB each, with 250 MB for the combined reader test | Enough for current data; this is not a monthly spending guarantee | — |
| 044 | Shorten prepared folder names and check the full identity inside | Long Windows paths failed | — |
| 045 | Run dbt as a separate command-line process | In-process calls share global state | In-process calls |
| 051 | Block publication when a reporting row count moves by more than 10% or five rows | Allows small weekly changes and stops large ones for review | — |
| 053 | Publish partial history only to a preview namespace in scratch | Keeps the full-history rule for production | — |
| 060 | Before a scheduled rebuild, compare data and transformation content, not the snapshot ID | The ID also changes with a new commit or a regenerated export | Comparing IDs only |
| 062 | Keep loading normalized Parquet for dbt | The raw archive does not create the 11 typed source tables | Removing the load without a replacement and tests |

## Dashboard and hosting

| ID | Decision | Why | Rejected |
|---|---|---|---|
| 068 | Build the dashboard with Plotly Dash and custom HTML/CSS, reading the active BigQuery release | Owner's choice after trying Data Studio | Data Studio as the product |
| 069 | Local dashboard uses a keyless, read-only identity through impersonation | The user login could not request a narrower scope | — |
| 070–072 | Selectable comparison years, searchable outcomes, one booster at a time, upcoming windows in ascending order, and every located site on a single-world map. Behaviour is defined in code and tests | Owner's reviews | Combined reuse filters (tried, then removed); a six-site map limit |
| 073 | Host on Render's free plan | Owner's choice; Render's keyless sign-in needs a paid plan | A paid plan |
| 074 | The hosted app has its own read-only identity, with one key kept only in Render's secret storage; the key-creation restriction was restored afterwards | The free plan cannot use keyless sign-in | Storing the key anywhere else |
| 095 | Publish the `docs/` folder of `main` with GitHub Pages, so the pipeline map has a public address linked from the README (2026-12-06) | GitHub shows an HTML file as source code. Pages is free for a public repository and needs no workflow; the other files in `docs/` are already public | A workflow that publishes only the map |
| 076 | Use one Cloud Scheduler job for health requests, with the GitHub workflow disabled as standby | GitHub scheduled runs arrived hours apart | GitHub as the only scheduler |
| 097 | Build each release's dashboard pages once and keep them in memory. Page views reuse the last check of the active release for four hours; **Reload latest release** checks at once (2026-12-06) | On the free plan the first request took 1.3–2.0 s, mostly building pages that are the same for every visitor until the weekly release. The check is a free table read, so this is for speed, not cost. Four hours is the owner's choice | Checking and building on every page view |
| 098 | The five-minute health request (076) starts a background load of the active release, so its pages are built before the first visitor. `/healthz` still answers at once. After a failed background load, the health request waits four hours before trying again (2026-12-07) | After a restart, a redeploy or a new release, the first visitor waited 11–15 s (14.7 s measured on 2026-12-07). Most requests find the release held and change nothing; a full load, about 120 MB billed, happens only after a restart or a new release. A failure after the query is billed, and retrying every five minutes could use up the daily query limit | A separate scheduled warm-up job, which would use the last free Cloud Scheduler job and cover only Sunday releases; loading inside the health response, where a slow or failed BigQuery call would fail Render's health check |

## Infrastructure, access and cost

| ID | Decision | Why | Rejected |
|---|---|---|---|
| 022 | Define infrastructure with Terraform | Owner's request | OpenTofu, an earlier placeholder |
| 085 | Use a paid billing account and stay within the free monthly allowances of every service used; anything expected to cost money needs the owner's approval first (2026-11-30) | The owner upgraded the account so that services do not stop with the Free Trial | Staying on the Free Trial |
| 086 | Limit BigQuery queries to 0.03 TiB per project per day with a custom quota. First set through the API (2026-11-30); declared in Terraform from 2026-12-02 so that it can be redeployed | The default was 200 TiB a day on a paid account. The limit is above the busiest day seen (17.4 GiB), and 31 days stay under 1 TiB. Google calls custom quotas approximate | The default limit |
| 087 | Run the path from the API to the dashboard as one scheduled Cloud Run job, with its saved state in a BigQuery dataset: one scheduled execution a week that repeats worker ticks (each at most 8 requests, 15 an hour overall) for at most 25 minutes of waiting, no retry or automatic takeover, a changed input built once, and publication and schedule off until a test run is reviewed (2026-11-30, schedule amended 2026-12-02) | Owner's request for one run a week. An early version had three daily slots, which the owner did not ask for. Repeating a failed build would use the query allowance. This ends the local-only retention in 035; Parquet still loads straight into BigQuery | Windows tasks; Cloud Storage; a separate identity per stage, which one job cannot use |
| 093 | Apply Terraform to the existing project, with its state in a versioned Cloud Storage bucket in `europe-west1` that keeps the 10 newest older versions. The bucket is made with `gcloud`, outside Terraform (2026-12-06) | The state existed only on the owner's PC, with no copy elsewhere. Versions allow going back after a wrong apply, and the backend locks the state during an apply. The owner chose the EU region; it costs a fraction of a cent a month | A dated copy in OneDrive; a local copy moved by hand; `us-central1`, which is free but outside the EU |
| 091 | Run Terraform format, validation and the mocked tests in CI, on Linux, in a clean checkout with no settings file or credentials (2026-12-04) | Only the operator's PC ran them, and its ignored settings file once changed the results | Relying on a local run before each merge |
| 094 | Protect `main`: a pull request with passing Linux, Windows and Terraform checks is required, also for administrators, with no review approval (2026-12-06) | The public app redeploys from `main`, and a direct push could skip the checks | Requiring a review, which a single owner cannot give; leaving `main` open |
| 089 | Email the owner when a pipeline execution fails or the scheduler cannot start it, using Cloud Monitoring. The address stays out of the repository (2026-12-02) | The owner wanted to know about a failed Sunday run, and nothing would have told them | Reading the log by hand; a private address in a public repository |
| 090 | Keep the €5 monthly budget the owner made by hand, with alerts at 50%, 90%, 100% and 150% of actual spend, and describe it in Terraform as an optional resource to adopt by import (2026-12-02) | It already existed, so a second budget would only duplicate emails; Terraform records it for redeployment | Creating a new budget |
| 088 | Build one pipeline image in two stages, leaving the uv cache and installer out of the final image, and keep only the current image (2026-11-30) | The job needs dbt and Dagster, and free image storage is 0.5 GiB | A collector-only image; keeping old images |
| 034 | Use a Google Cloud CLI user login with the `cloud-platform` scope locally | The BigQuery-only scope failed before sign-in; the owner approved the wider one | A separate desktop sign-in client, kept only as an unused fallback |
| 048 | Measure billed bytes before enabling any schedule | An hourly build would have exceeded the free query allowance | Hourly builds |
| 058 | Scheduled publication needs a free-tier scope confirmation and a usage reserve | Allowances apply per billing account, while the check sees one project | Publishing on project figures alone |
| 061 | Also store exact API responses in BigQuery, and keep local raw files and state | Adds a durable archive; cloud restore of the worker is not proven | Replacing local files |
| 064 | Prove checkpoint recovery and duplicate protection before any hosted worker; no automatic takeover | A request may already have reached the source when a run stops | Automatic takeover |
| 066 | Enforce and check the request limit before any further Cloud Run test | A test limited to one request made seven | Running the old image again |

## AI harness and documentation

Decided on 2026-11-28.

| ID | Decision | Why | Rejected |
|---|---|---|---|
| 077 | Use Claude only; `CLAUDE.md` replaced `AGENTS.md` | Codex is no longer used, and a parent `CLAUDE.md` stops `AGENTS.md` from loading by default | Keeping both through an import |
| 078 | One home for each fact. The project brief is merged into the README; status lives in the roadmap; the infrastructure README, metric document and three mockup notes are removed | The same status appeared in up to eight files, with stale and conflicting statements | Renaming this log to `MEMORY.md`, which would clash with Claude's own memory index |
| 079 | Metric and model definitions live in dbt: descriptions, documentation blocks and an exposure. The block file is `models/marts/docs.md` because dbt did not read one at its project root | Definitions sit beside the models, and dbt can build a documentation site | A formal dbt semantic layer for now: the dashboard reads marts directly, so those definitions would not drive its numbers |
| 080 | Keep the harness small: permission rules, a Ruff check after Python edits, a `/finish-step` skill run only by the owner, and tests that compare documents with code | Add a piece only for a real need | For now: custom agents; extra rule files; a stop hook running the two-minute test suite (CI runs it); a hook that rewrites files |
| 082 | Record maintenance work, such as this AI setup, in the roadmap without a new Step number (2026-11-29) | Numbered Steps are the product's release milestones | A new Step number |
| 083 | Run `/finish-step` on the work branch before merging. If there is nothing to review, it asks which merge to compare with `main` as it was before (2026-11-29) | Document updates reach `main` in the same pull request as the work | Running it after merging as the normal flow, which needs a second pull request and can redeploy the app |
| 092 | Keep a pipeline map, `docs/pipeline-map.html`, built from `docs/pipeline-map/map.json` with a copy of a shared kit (renderer, fonts, build and check scripts) that the owner's other data projects reuse. Its stamp is the date the map was last checked against the code (2026-12-06) | It is meant for visitors from the repository and the dashboard. The owner wants the same map, with the same design, in other projects. A commit cannot name its own ID, so a commit stamp would always be one commit behind | A page edited by hand for this project only; a stamp with a commit ID |

## Replaced and historical entries

| IDs | Subject | Now |
|---|---|---|
| 007 | Output kept per run only | Replaced by 014 and 020 |
| 008 | First production proposal with Cloud Storage and scheduled GitHub runs | Replaced by 035, 062 and 068 |
| 021, 028, 047, 049, 054–056, 059, 067 | Data Studio product, accounts, report access and prototype pages. Any access exception applied only to the private prototype | Replaced by 068 |
| 029, 030 | Early Terraform template | Replaced by 031, 035 and 036 |
| 032, 033 | Desktop sign-in client for local dbt | Replaced by 034 |
| 037, 057, 065, 075 | Records of particular runs and deployments | See Git history |
| 039 | CI installs the warehouse packages | Merged into 010 |
| 063 | Cloud Run with a scheduler as a possible weekly runtime | Replaced by 087 |
| 031 | BigQuery free allowances only, with no account upgrade | Replaced by 085 |
| 036 | Apply Terraform to the existing project and keep state local | Replaced by 093 |
| 050, 052 | Collection as a local Windows task; warehouse chain run locally | Replaced by 087; deployment status is in the roadmap |
