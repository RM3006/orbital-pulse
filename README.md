# Orbital Pulse: The Industrialization of Space

**How is access to orbit changing: who launches, how reliably, and with how much reuse?**

Live dashboard: **[space-launch-atlas.onrender.com](https://space-launch-atlas.onrender.com/)**.
It runs on a free hosting plan and shows the date of the data it displays.

Pipeline map: **[how the weekly run works, step by step](https://rm3006.github.io/orbital-pulse/pipeline-map.html)**.

*Screenshot of the Render app first page*

![Overview page of the Orbital Pulse dashboard: launch attempts by year and by provider](docs/images/dashboard-overview.png)

## About the project

Orbital Pulse turns public records of orbital launch attempts worldwide into an interactive
dashboard. It shows how many rockets fly each year and who flies them, how often launches
succeed, where rockets launch from, and how often boosters land and fly again. It also lists
the launches planned for the next 90 days.

The records come from [Launch Library 2](https://thespacedevs.com/llapi), a
community-maintained launch database, and go back to 1957, the year of the first orbital
launch. Once a week, a pipeline in Google Cloud collects new records, checks them and
updates the dashboard.

The dashboard is for anyone curious about the space industry. Analysts can filter and
compare providers, rockets and years. Technical readers can follow each number back to the
source records and the checks it passed.

## What the dashboard shows

| Page | Content |
|---|---|
| Overview | Orbital attempts per year, year-to-year comparison and which providers drove the change |
| Providers & vehicles | Outcomes by vehicle configuration, family or provider, with sample sizes |
| Spaceports | Map of launch sites, monthly activity and time between observed attempts |
| Reuse & landings | Flight history of each booster, supported turnaround and landing outcomes |
| Upcoming & coverage | Launches whose reported window overlaps the next 90 days, plus data coverage |

## Scope

**Release 1 (live and complete): launch analytics.** Launch activity from 1957, with
comparisons focused on 2000 onward; launch outcomes; spaceports; reuse and landings where
the source records them; and a 90-day upcoming view that keeps the source's date precision.
Version 1.0.0 was validated on 13 December 2026, when the first scheduled data refresh ran
from the source to the dashboard without help.

**Release 2 (planned, not started): satellites and spacecraft.** Payload, mission and object
details, with measured match coverage between sources.
[GCAT](https://planet4589.org/space/gcat/index.html) is the intended first extra source.

**Out of scope:** live telemetry, satellite tracking, collision avoidance, complete missile
or suborbital coverage, financial estimates and failure predictions.

## About the data

- [Launch Library 2](https://thespacedevs.com/llapi) is community-maintained, so it is a
  useful record but not an independently verified census.
- Missing values are shown as unknown rather than guessed, and gaps in the data stay
  visible.
- Every response from the source is saved unchanged, so any result can be rebuilt and
  checked.
- Launches, booster flights, landings and schedule changes are counted separately. Each is
  shown on its own, not combined into a single score.

## How it works

```mermaid
flowchart LR
    LL2[Launch Library 2 API] --> Raw[Raw JSON with checksums]
    Raw --> State[SQLite state and history]
    State --> Parquet[Validated Parquet]
    Parquet --> Source[BigQuery source tables]
    Source --> DBT[dbt models and tests]
    DBT --> Gate[Release checks]
    Gate --> Release[Retained reporting release]
    Release --> App[Plotly Dash app on Render]
    Raw --> Archive[BigQuery raw-response archive]
```

A release becomes visible only after it passes the checks. If anything fails, the previous
release stays active.

**Stack:** Python 3.12, uv, httpx, Pydantic, Polars, SQLite, Parquet, BigQuery, dbt Core,
Dagster, Plotly Dash with custom HTML/CSS, Terraform, Render and GitHub Actions.
Google Cloud Scheduler sends the hosted app a health request. A Cloud Run job runs the whole
path from the API to the dashboard once a week, on Sundays. It is designed to stay within
Google Cloud's free monthly allowances.

**Names:** the project and its repository are called Orbital Pulse (`orbital-pulse`).
Technical names keep the earlier project name: the Python distribution `space-launch-atlas`,
the package `launch_atlas`, the BigQuery datasets `space_launch_atlas_*`, the `sla-`
identities and release IDs, and the dashboard's address.

## Try it offline

These commands need [uv](https://docs.astral.sh/uv/). The first installation downloads
packages; the demo itself needs no network and no cloud account.

```powershell
uv sync --locked --group warehouse --group app --python 3.12
```

```powershell
uv run --no-sync python -m launch_atlas import-raw --input tests/fixtures/ll2_history_1957.json --observed-at 2026-11-01T17:04:49.556708+00:00 --orbital-only --run-id demo-1957
```

```powershell
uv run --no-sync python -m launch_atlas replay --run-id demo-1957
```

The demo rebuilds three real launches from 1957 from a saved response. If the run ID
already exists, run only the `replay` command. Running the dashboard needs access to the
project's BigQuery data. The [operations guide](docs/operations.md) covers every command.

## Documentation

| Document | What it answers |
|---|---|
| [Architecture](ARCHITECTURE.md) | How does it work, and what are the trade-offs? |
| [Roadmap](ROADMAP.md) | What is the current status, and what is next? |
| [Releases](https://github.com/RM3006/orbital-pulse/releases) | Which versions were released, and what does each contain? |
| [Pipeline map](https://rm3006.github.io/orbital-pulse/pipeline-map.html) | What happens in the weekly run, from the schedule to the dashboard? |
| [Decisions](docs/decisions.md) | What was chosen, and why? |
| [Operations](docs/operations.md) | How do I run, check, deploy and recover it? |
| [Data sources](docs/data_sources.md) | Where does the data come from, and what are its limits? |
| [Metric definitions](models/marts/docs.md) | How is each metric calculated? |
| [Test data](tests/fixtures/README.md) | Where do the test files come from? |
| [CLAUDE.md](CLAUDE.md) | What rules does the AI coding agent follow? |

## Licence and attribution

Code: [MIT](LICENSE). Source data comes from [The Space Devs](https://thespacedevs.com/) and
is subject to its own
[terms](https://github.com/TheSpaceDevs/Tutorials/blob/main/faqs/faq_TSD.md#terms-of-use).
Launch-provider photographs are not downloaded or displayed. Map tiles are attributed to
CARTO and OpenStreetMap. The project is independent of launch operators.
