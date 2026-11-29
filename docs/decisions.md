# Decisions

The project's record of choices and their reasons. It holds no status and no run reports:
status is in the [roadmap](../ROADMAP.md).

**Adding a decision:** use the next ID, say what was chosen, why, and what was rejected. If a
newer decision replaces an older one, move the old ID to
[Replaced and historical entries](#replaced-and-historical-entries). A dash means nothing was
recorded; do not invent a reason afterwards.

Decisions 001–076 were made from 2026-11-01 to 2026-11-23. Their earlier full wording,
including dated run evidence, is in Git: `git show dcf762f:docs/decisions.md`.

## Product and scope

| ID | Decision | Why | Rejected |
|---|---|---|---|
| 001 | Keep the folder name `orbital-pulse`; the package is `space-launch-atlas` / `launch_atlas` | — | — |
| 009 | MIT for project code; attribute The Space Devs data separately | Source data and images have their own terms; images are not rendered | — |
| 023 | Satellite and spacecraft detail belongs to release 2 | It needs reviewed identifier and source coverage | — |
| 024 | Call delivery milestones "Step" | Chosen with a consolidation into fewer documents; document layout is now decision 078 | Separate execution plans and guides |
| 038 | Publish the code in the public `RM3006/orbital-pulse` repository | User request | — |
| 081 | Keep the owner's name, personal email and credentials out of project files and source requests; the licence names "Space Launch Atlas contributors" (2026-11-28) | Owner's requirement; the repository is public | — |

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
| 050 | Run collection as a local Windows task: finish history, then refresh weekly | User request; no paid or cloud runner | — |

## Warehouse and releases

| ID | Decision | Why | Rejected |
|---|---|---|---|
| 027 | Keep warehouse libraries in an optional group; keep dbt Core below 1.12 | Version 1.12 selected an experimental parser whose build failed certificate checks | Weakening TLS checks |
| 035 | Keep raw files local and load prepared Parquet straight into BigQuery | User chose local retention | Cloud Storage |
| 041 | Keep Dagster | A Windows stall was traced to a sandbox blocking local sockets, not to Dagster | — |
| 042 | Copy reporting rows into retained tables before switching the active release | Allows safe publication and rollback; BigQuery transactions cannot create permanent tables | Rebuilding from changeable data |
| 043 | Cap pipeline queries at 100 MB each, with 250 MB for the combined reader test | Enough for current data; this is not a monthly spending guarantee | — |
| 044 | Shorten prepared folder names and check the full identity inside | Long Windows paths failed | — |
| 045 | Run dbt as a separate command-line process | In-process calls share global state | In-process calls |
| 051 | Block publication when a reporting row count moves by more than 10% or five rows | Allows small weekly changes and stops large ones for review | — |
| 052 | Run the warehouse chain locally while collection is paused | State and credentials are local; no paid runner | A hosted runner without durable state |
| 053 | Publish partial history only to a preview namespace in scratch | Keeps the full-history rule for production | — |
| 060 | Before a scheduled rebuild, compare data and transformation content, not the snapshot ID | The ID also changes with a new commit or a regenerated export | Comparing IDs only |
| 062 | Keep loading normalized Parquet for dbt | The raw archive does not create the 11 typed source tables | Removing the load without a replacement and tests |

## Dashboard and hosting

| ID | Decision | Why | Rejected |
|---|---|---|---|
| 068 | Build the dashboard with Plotly Dash and custom HTML/CSS, reading the active BigQuery release | User choice after trying Data Studio | Data Studio as the product |
| 069 | Local dashboard uses a keyless, read-only identity through impersonation | The user login could not request a narrower scope | — |
| 070–072 | Selectable comparison years, searchable outcomes, one booster at a time, upcoming windows in ascending order, and every located site on a single-world map. Behaviour is defined in code and tests | User reviews | Combined reuse filters (tried, then removed); a six-site map limit |
| 073 | Host on Render's free plan | User choice; Render's keyless sign-in needs a paid plan | A paid plan |
| 074 | The hosted app has its own read-only identity, with one key kept only in Render's secret storage; the key-creation restriction was restored afterwards | The free plan cannot use keyless sign-in | Storing the key anywhere else |
| 076 | Use one Cloud Scheduler job for health requests, with the GitHub workflow disabled as standby | GitHub scheduled runs arrived hours apart | GitHub as the only scheduler |

## Infrastructure, access and cost

| ID | Decision | Why | Rejected |
|---|---|---|---|
| 022 | Define infrastructure with Terraform | User request | OpenTofu, an earlier placeholder |
| 031 | Stay within BigQuery's free monthly allowances (1 TiB of queries, 10 GiB of storage); no account upgrade and no trial credit beyond them | No-cost requirement | Paid use |
| 034 | Use a Google Cloud CLI user login with the `cloud-platform` scope locally | The BigQuery-only scope failed before sign-in; the user approved the wider one | A separate desktop sign-in client, kept only as an unused fallback |
| 036 | Apply Terraform to the existing project and keep state local | User authorization; Cloud Storage is not used | A Cloud Storage state backend |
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
| 080 | Keep the harness small: permission rules, a Ruff check after Python edits, a `/finish-step` skill run only by the user, and tests that compare documents with code | Add a piece only for a real need | For now: custom agents; extra rule files; a stop hook running the two-minute test suite (CI runs it); a hook that rewrites files |
| 082 | Record maintenance work, such as this AI setup, in the roadmap without a new Step number (2026-11-29) | Numbered Steps are the product's release milestones | A new Step number |
| 083 | Run `/finish-step` on the work branch before merging. If there is nothing to review, it asks which merge to compare with `main` as it was before (2026-11-29) | Document updates reach `main` in the same pull request as the work | Running it after merging as the normal flow, which needs a second pull request and can redeploy the app |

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
| 063 | Cloud Run with a scheduler as a possible weekly runtime | Still not approved; see the roadmap |
