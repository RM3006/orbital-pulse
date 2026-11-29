---
name: finish-step
description: Close a delivery Step by running the checks and updating the project documents.
disable-model-invocation: true
argument-hint: "[Step number or short name]"
---

# Finish a Step

Step to close: $ARGUMENTS

If it is unclear which Step this is, or what was meant to be done, ask before changing
anything. This skill gives no permission to commit, push, publish, deploy, change cloud
resources or call live APIs.

## 1. See what changed

Run `git status` and review the diff against `origin/main`, including uncommitted changes.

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

Do not read or edit `ARCHITECTURE.md` unless I ask. If the Step changed the design, ask
whether I want it reviewed.

Put each fact in one place and link to it. Check facts against the code or a command you
ran; say what you could not verify.

## 4. Confirm and report

Run the offline tests again; they check document links, tables and command coverage.

Report what was finished, the check results, which documents changed, what was not
verified and any open question. Leave the changes uncommitted unless I ask otherwise.
