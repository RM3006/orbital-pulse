# Roadmap

Last updated: 2026-11-29.

This is the only place for current status and next actions. Earlier dated run reports are in
Git history: `git show dcf762f:ROADMAP.md`.

## Steps

| Step | Deliverable | Status |
|---|---|---|
| 0 | Check the source, its terms, response shapes and limits | Complete |
| 1 | Local pipeline, tests and CI | Complete |
| 2 | Full history and observed changes | Complete. Backfill 1957–2026 and full raw replay audit passed |
| 3 | BigQuery warehouse and safe reporting releases | Complete. A production release is active |
| 4 | Operating schedule | Not running. Local tasks are disabled; no hosted collection |
| 5 | Dashboard and portfolio | App is public. Longer operating checks are open |
| 6 | Satellite and spacecraft detail (release 2) | Planned |

Steps 0 to 5 deliver release 1; Step 6 is release 2.

Maintenance outside the numbered Steps: the Claude Code setup and the documentation
cleanup are complete and were merged into `main` on 2026-11-29.

## Current state

"Checked" means verified on the date shown. "Recorded" means taken from local run files or
earlier records and not checked again against the live service.

| Item | State | Basis |
|---|---|---|
| Accepted local data | Revision 220: 7,686 current launch records, 7,739 observation events, no conflicts | Checked 2026-11-29, local files |
| Latest local export | 6,908 orbital attempts and 178 upcoming entries | Checked 2026-11-29, local files |
| Data cut | Last complete source refresh on 2026-11-14. No data has been refreshed since | Checked 2026-11-29, local files |
| Production release | `sla-release-v1-46fb47e6c45d91744562b749`, published 2026-11-15 from revision 220 with 108 dbt tests | Recorded, local run files; BigQuery not queried |
| Deployed code | Render reported a successful deployment of `80df541`, then the head of `main`. The app shows no code version | Checked 2026-11-29, GitHub deployment records |
| Public app | Healthy. Overview and Upcoming & coverage loaded the 14 November data with 6,908 orbital attempts; the other three pages were not opened | Checked 2026-11-29 |
| Cloud Scheduler health job | In local Terraform state on 2026-11-28; first automatic run succeeded on 2026-11-23 | Recorded; live job not queried |
| GitHub keep-alive | Disabled by repository variable, so scheduled runs skip | Checked 2026-11-29 |
| Windows tasks `OrbitalPulse-LL2` and `OrbitalPulse-Warehouse` | Disabled, and they point to an old project folder that no longer exists | Checked 2026-11-29 |
| Local worker | Waiting for its weekly refresh; the due date of 2026-11-21 passed while disabled | Checked 2026-11-29, local files |
| Cloud Run job | On 2026-11-28, local Terraform state pointed to the image tagged 2026-11-11 20:14, built before the test that exposed the ignored one-request limit. The code is fixed | Recorded; live job not queried. **Do not run it** |
| Raw-response archive | 322 rows after the 2026-11-14 refresh | Recorded |
| Local checks | Ruff, Pyright and 160 offline tests, including `dbt parse`, pass; 3 cloud or live tests are excluded. Terraform files did not change, and their 8 mock tests passed | Checked 2026-11-29 |
| AI safety rules | Reading a dummy secret file was refused. Approval prompts appeared for a push and a merge; other "ask first" rules were not tried one by one | Secret block checked 2026-11-28; prompts confirmed by the owner 2026-11-29 |

The upcoming view was frozen on 2026-11-14 and covers 90 days from that date. It becomes
less useful until a new release is published.

## Next actions

### Operations

1. Decide whether to restart data refreshes. If yes, first replace the old Windows task
   registrations ([how](docs/operations.md#fix-the-old-windows-task-registrations)).
2. Observe the hosted app: the health job over 24 hours or more, memory use, restarts and
   renewal of the reader's access token.
3. Before any further Cloud Run run, build and deploy an image with the request-limit fix.
4. Back up the local Terraform state.
5. Before the Google Cloud Free Trial ends, decide how billing continues while staying
   within the free allowances.

### Hosted data collection (not approved)

It needs durable state and checkpoints, handling of a request whose result is unknown, a
check of network transfer cost and a billing decision.

### AI setup

- Once this setup has proved itself, extract its general parts into a starter template for
  other projects.

### Next release publication

The metric definitions moved into dbt on 2026-11-28, which changes the transformation code
hash. The next warehouse run will treat the inputs as changed and build a new candidate,
even if the source data is the same.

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
- Old per-snapshot source tables are never deleted; watch BigQuery storage.

The earlier private Data Studio reports are prototypes and are not part of the product.
