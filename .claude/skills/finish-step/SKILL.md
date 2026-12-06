---
name: finish-step
description: Before merging, close a delivery Step by running the checks and updating the project documents.
disable-model-invocation: true
argument-hint: "[Step number or short name]"
---

# Finish a Step

Step to close: $ARGUMENTS

Run this on the work branch **before merging**, so that the document updates reach `main`
in the same pull request as the work.

If it is unclear which Step this is, or what was meant to be done, ask before changing
anything. This skill gives no permission to commit, push, publish, deploy, change cloud
resources or call live APIs.

## 1. See what changed

Run `git fetch origin`, `git status` and `git diff --merge-base origin/main`. The diff
covers the branch's commits and uncommitted changes since the branch left `main`. Also read
new, untracked files.

If there is no change to review, the work has probably been merged already:

1. List recent merges: `git log origin/main --merges -3 --format="%h %cs %s"`.
2. Show me the latest one and ask whether it is the work to close. Do not assume it is.
3. Once I confirm which merge, review `git diff <merge>^1 <merge>`. It compares `main` as
   it was before that merge with `main` after it.
4. Tell me that the document updates will need their own pull request.

If the work reached `main` without a merge commit, ask me which commits to review.

## 2. Run the checks

Run the checks listed under **Commands** in `CLAUDE.md`. Include the Terraform checks if
`infra/terraform/` changed. Do not run cloud, integration or live tests unless I approve.

If a check fails, report the output and stop. Do not mark the Step finished.

## 3. Update only what the change affects

| Document | Update when | How |
|---|---|---|
| `ROADMAP.md` | Always; finishing a Step is when to read it | Update the Step table, current state and next actions. Mark each state "Checked" with the date, or "Recorded". No run logs |
| `docs/decisions.md` | A choice was made | Next ID: what, why, what was rejected. Write a dash for an unrecorded reason |
| `docs/operations.md` | A command, script, flag or procedure changed | Exact command, effect, expected result and whether it was tested |
| `README.md` | Purpose, scope, features or quick start changed | Keep it for visitors; no status log |
| Model YAML and `models/marts/docs.md` | A model or metric changed | Describe what the SQL does |
| `CLAUDE.md` | A rule, command or trap changed | Keep it short |
| `docs/pipeline-map/map.json` | The weekly run's steps, tools, data, schedule or failure handling changed | Check the map against the code, edit `map.json`, set `checked` to today, then rebuild and check the page (`docs/operations.md`, Pipeline map) |

Before a merge, write statements that will still be true once the work is on `main`. Do not
claim a merge, deployment or live check that has not happened.

Do not read or edit `ARCHITECTURE.md` unless I ask. If the Step changed the design, ask
whether I want it reviewed.

Put each fact in one place and link to it. Check facts against the code or a command you
ran; say what you could not verify.

## 4. Confirm and report

Run the offline tests again; they check document links, tables and command coverage.

Report what was finished, the check results, which documents changed, what was not
verified and any open question. Leave the changes uncommitted unless I ask otherwise. Before
a merge, remind me to commit these updates with the work.
