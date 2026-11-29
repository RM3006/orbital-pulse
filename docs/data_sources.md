# Data sources

Where the data comes from, how it is requested and what it cannot show. Table grains and
metric definitions live in dbt: [source tables](../models/staging/sources.yml) and
[metric definitions](../models/marts/docs.md).

## Launch Library 2

The only source in release 1 is [Launch Library 2](https://thespacedevs.com/llapi) (LL2), a
community-maintained database by The Space Devs.

- Production base: `https://ll.thespacedevs.com/2.3.0/`. The development host is not used.
- References: [OpenAPI schema](https://ll.thespacedevs.com/2.3.0/json),
  [FAQ](https://github.com/TheSpaceDevs/Tutorials/blob/main/faqs/faq_LL2.md) and
  [terms](https://github.com/TheSpaceDevs/Tutorials/blob/main/faqs/faq_TSD.md#terms-of-use).
- The terms allow derived uses, discourage passing on unchanged data, disclaim accuracy and
  encourage attribution. Recheck them before changing how data is published.
- Code and source data are licensed separately. API access gives no image licence, and
  images are not downloaded or displayed.
- On 2026-11-01 the documentation stated 15 requests per hour without authentication, and
  the FAQ allows at most 100 results per request. The client enforces its own rolling limit
  of 15 per hour. No token is used.

## What is requested

| Query | Endpoint | Orbital filter |
|---|---|---|
| History and recent launches | `launches/previous/` | `include_suborbital=false` |
| Upcoming launches | `launches/upcoming/` | `include_suborbital=false` |
| Corrections by source update time | `launches/previous/` | `include_suborbital=true`, bounded windows only |

All queries use `mode=detailed`. Normal mode omits booster flights and structured payloads.
Pages follow same-host offset links, so no request per launch is needed. How the windows are
planned is described in [Architecture](../ARCHITECTURE.md#2-frozen-plans).

## Source status values

| Source ID | Source label | Treatment |
|---|---|---|
| 1, 2, 5, 8 | Go, TBD, Hold, TBC | Not yet launched |
| 3 | Launch Successful | Success |
| 4 | Launch Failure | Failure |
| 7 | Partial Failure | Partial failure |
| 6, 9 | In Flight, Payload Deployed | Launched; outcome unresolved |
| Any other | | Unknown; the run fails its quality check |

A launched status with a missing launch time, or one later than the observation, also fails
the quality check.

## Date precision

LL2 calls the launch time **NET**. No separate actual-liftoff time was found, so the name is
kept even for past launches. A precision ID is accepted only when its name matches:

| Precision ID | Interval |
|---|---|
| 0, 1, 2, 5 | Second, minute, hour, day |
| 7 | Month |
| 11 | Quarter |
| 13 | Half year |
| 14 | Year |

Intervals are half-open: they include the start and exclude the end. For coarse dates, NET
is often a placeholder such as the last day of the period, so a query on NET alone does not
select the whole window. Missing or unsupported precision stays unknown.

## Missing values and coverage

- Raw responses keep every field the source sends, including unknown ones.
- An empty payload list means zero returned entries. It does not show how many payloads
  flew; some missions name satellites in their description while the list is empty.
- A supplied booster field can be an empty list. Neither the field nor the recorded rows
  show that hardware history is complete.
- Missing hardware and landing fields stay null. Nothing is inferred from an empty list.
- Provider and site countries are the source's current values, not historical ones.
- A missing or unknown mission orbit means unknown scope. In one saved upcoming window,
  three HASTE flights had no mission although the orbital filter was on;
  [Rocket Lab describes HASTE as suborbital](https://rocketlabcorp.com/launch/haste/). No
  correction is made from names.
- A finished query shows that the query finished, not that LL2 or the world is complete.
  Offset pagination can change while it is read.

## Provenance and storage

| Layer | What is kept |
|---|---|
| Raw run | Gzipped response bytes, SHA-256 of the original bytes, query, request and receipt times, HTTP status, pagination and run status |
| State | Current record, every accepted change, sightings, conflicts and plan windows |
| Export | Parquet tables, a quality report and checksums |
| BigQuery archive | One row per HTTP response, with the exact bytes, checksum and request details. Network failures with no response are not archived |

Offline imports are marked as such. They enter rebuilt state only when named explicitly.

## Dated evidence

These files are records from particular dates, not current totals or test expectations.

| File | Content |
|---|---|
| [source_verification.json](source_verification.json) | First live check of LL2 on 2026-11-01 |
| [history_fixture_provenance.json](history_fixture_provenance.json) | The saved 1957 page used as a test fixture |
| [upcoming_verification.json](upcoming_verification.json) | A saved upcoming window |
| [step2_verification.json](step2_verification.json) | History and refresh checks |

`scripts/verify_source.py` produced the first check. Do not run it again casually: it calls
the live API outside the shared request ledger.

## Possible later sources

| Source | Use | Notes |
|---|---|---|
| [GCAT](https://planet4589.org/space/gcat/index.html) | Release 2: identifier matching and measured payload coverage | CC BY 4.0. Its [launch file](https://planet4589.org/space/gcat/tsv/launch/launch.tsv) was downloaded once for research on 2026-11-08 (76,024 records across several launch categories). It uses other identifiers and definitions, and none of it has been merged |
| CelesTrak | A defined orbital question | Not used |
| ESA DISCOS | A defined question | Needs account access and a terms check; not used |

Test data provenance is in [tests/fixtures/README.md](../tests/fixtures/README.md).
