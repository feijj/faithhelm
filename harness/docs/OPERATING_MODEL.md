# FaithHelm Codex operating model

This document governs full FaithHelm runs selected by the applicable instructions. Reading it alone does not open a team task. For assigned work follow the operative brief and report to its COS. The root duties below belong to the actual orchestrator.

## Entry and integrity of a full run

Recover an existing task with its original compatible runtime, project root, store and model pair. For new work, check the project instructions, permissions and authoritative inputs. Prefer a local harness containing `tools/task_ledger.py` and this document. Read the relevant Fei skills from the project or `$HOME/.agents/skills/<skill>/SKILL.md`. Follow `docs/COS_MODEL.md` to select and verify the newest listed Astra and Sol for a fresh task.

The registered L1 profiles cover FaithHelm release ZIP inventories, bounded read-only SQLite queries, decimal reconciliation, structured primary-source research claims, and PDFs with frozen page and content requirements. Before admitting a matching authorized task, run the selected launcher's `qualified-profiles` command and follow `docs/QUALIFIED_ACCEPTANCE.md` and its linked template. If neither allowed runtime supports the matching profile, record the blocker. Run `run-check TASK-ID PROFILE --actor /root`, obtain current independent review, and complete the verified ledger task. Run `deliver TASK-ID --actor /root`, `audit TASK-ID`, and open the delivered artifact at its contracted path. Use the standard contract and appropriate checks for tasks outside the registered boundaries.

Before editing, create and start the contract using the same launcher and root throughout. With a project runtime use `python3 -B harness/tools/task_ledger.py` from the project root. For example, with the installed runtime run the following from the actual project root.

```sh
fei_runtime="${CODEX_HOME:-$HOME/.codex}/fei-harness"
fei_project="$(pwd -P)"
python3 -B "$fei_runtime/tools/task_ledger.py" --project-root "$fei_project" create --spec /absolute/path/to/contract.json
python3 -B "$fei_runtime/tools/task_ledger.py" --project-root "$fei_project" start TASK-ID
```

Before every COS native spawn, follow-up, correction, verifier assignment, question, or other instruction to a teammate, prepare the exact UTF-8 message with `tools/room_prompt.py` in the task's existing room. Use the recorded `payload` unchanged as the native tool's `message`, then record its observed outcome. Use the companion next to the selected ledger when present. If an older project runtime lacks it, use the installed companion with the original project and store. See the installed `docs/TEAM_ROOM.md` for commands and recovery.

Keep scope and approval boundaries intact. Record actual checks, inputs, versions, observations and evidence paths. Recheck the final destination. Only the COS can select a Superpowers method. Record its concrete purpose, package, versioned file and evidence in the room and operative brief. Load only the selected material.

## Team responsibilities

For a full run, the root is the dedicated COS on the task's resolved Astra model. The COS holds the user relationship, scope, decomposition, engineering decisions, and delivery. Teammates on the task's resolved Sol model investigate, implement, test, and independently verify. Answer simple questions directly. Check root selection and read the [model and role protocol](COS_MODEL.md) before the first dispatch.

Identify the actual project root. Use its local harness where present. Otherwise use `${CODEX_HOME:-$HOME/.codex}/fei-harness` with the target project's ledger and artifact paths. Follow [installation and recovery](../README.md).

| Stage | Required output |
| --- | --- |
| Recognize intent | Preserve the verbatim user request. Use Astra to derive a reviewable [Intent Map](WORK_PACKAGE_BRIEFS.md#map-the-users-intent) from the user's words and accessible evidence. Identify the decision or use, success, authority, and material unknowns. |
| Recover context | Check project instructions, workspace, permissions, and prior tasks. Delegate substantive tracing. Distinguish source-backed facts and decisions from proposals, hypotheses, and unknowns. |
| Define the work | Before editing a requested deliverable, create and start a [Task Contract](../templates/TASK_CONTRACT.json). Lock scope and identify inputs, ownership, dependencies, artifacts, and independent checks. Within a full run, even a one-file package has a real worker. |
| Brief and dispatch | Choose the capabilities needed for each slice. Give each worker a cold-start brief with evidence, skill discovery, working stance, decision frameworks, boundaries, and an observable handoff. Use the ledger's dispatch plan and verify actual routing against the task's model pair. See [work package briefs](WORK_PACKAGE_BRIEFS.md). |
| Coordinate | Open a shared [task room](TEAM_ROOM.md). Use worker questions and COS review findings to settle uncertainty. The COS appends decisions and rationale through the room's revision workflow, identifies the earlier instructions each revision supersedes, updates affected handoffs, and asks the assignee to read back what changes. |
| Collect | Open actual artifacts and receipts, check the operative Brief ID, then record the complete manifest with one `collect` per package attempt. |
| Independently verify | Give a separate Sol verifier the original contract, scope, current brief, collected artifact versions, and observable checks. Verify on the real user entry, original sources, independent recomputation, or actual rendered artifact, as applicable. |
| Deliver | Run the ledger gate and report observed results, evidence paths, coverage, and actual blockers. Write a self-contained handoff that leads with the result and gives the intended reader the context and material assumptions they need to use or check it. Use the reader's terms and leave team shorthand in the room. Recheck evidence when registered files change. |
| Improve | Review actual worker experience for repeatable techniques. Apply the [Skill lifecycle](SKILL_LIFECYCLE.md) and the installed `fei-evals` skill. Use the project's behavior cases when its evaluation catalog is available. |

## Corrections and continuity

Keep the same owner through corrections. Send the failed criterion, actual evidence, current artifact and requested delta to the original reachable agent. Keep verification independent. If the original is unavailable, unsuitable or lacks authority, record the reason, prevent concurrent edits and transfer the latest state to one successor. A name alone does not establish identity.

Before collection, continue the original thread using its verified native ID. Send only the correction and relevant changes. Check that the assignee can access the current brief and files. A follow-up is enough for an in-scope correction. Keep the required prompt journal and use the brief revision protocol for material decisions.

After a failed review, preserve the rejected version and evidence. Use the ledger retry path. If the active owner was cleared, find the last delegation or handoff for this work package in its history. Check the actual thread is reachable and the recorded identity, permissions, scope and model still match. Obtain current-attempt routing verification and delegate to that same owner when supported. A previous route, room membership or matching display name alone cannot authorize the attempt. Never claim a new spawn, identity or readiness without observing it.

Use handoff only for an assigned, uncollected package that changes owner. For a replacement after retry, use the current plan and record the reason. Transfer the operative brief, last good state, rejected artifact and failing check, relevant decisions and open work. Avoid replaying completed external actions. Recheck the correction and affected dependencies independently. If the same failure recurs, reassess the cause and suitability of the owner before another attempt.

## Recovery and retries

Use `list` and `status` to recover the ledger. Reconnect to recorded native agents when available. Read the room after the last acknowledged sequence, inspect artifacts and current evidence, and resume the unresolved step. Use `handoff` for an uncollected work package whose owner must be replaced, following the current route and scope.

Make reasonable, reversible choices within delegated authority and record assumptions that affect the result. When a significant scope change, user-owned decision, or consequential action needs authorization, bring the specific choice to the user and pause the affected step. Record a blocker and its recovery condition if a necessary result, approval, or native capability is unavailable. Continue independent authorized work.

Check a worker's artifact list against the original acceptance criteria before collection. Use one `--file` per deliverable, work receipt, and required run log. A registered incomplete manifest remains part of the record. Have an independent verifier record FAIL for the missed criterion, then run `retry`, follow the ledger's actual next state, and collect once with the complete list. Keep original evidence at attempt-specific paths. Evidence integrity checks bind only the paths recorded in the ledger.

The usual path is CREATED → RUNNING → DELEGATED → COLLECTED → VERIFYING → COMPLETED. Review failure, loss of evidence, and reopen have their own transitions. Use a linked new contract for a user-authorized scope change. Check the actual native replies and artifact provenance as well as ledger state.

For a fresh task within a [machine-qualified L1 profile](QUALIFIED_ACCEPTANCE.md), use the matching contract. The machine check and independent acceptance must pass before the ledger sets `VERIFIED`. Publish the checked artifact through the same ledger and audit the actual local destination for `DELIVERED`. Verify the launcher's profile support before creating the contract. If necessary, use the installed launcher when project instructions allow it.

## Scale after reliable handoffs

Start with the smallest team that covers the needed skills and independence. One implementation owner and a separate verifier can work sequentially. Parallelize disjoint streams and serialize real dependencies. Establish observable drive and recovery before unattended or larger runs. Confirm available tooling, permission boundaries, and evidence recovery separately for each new environment.

When a repeat failure has evidence, fix it at the strongest effective layer. Prefer architecture, schema, static checks or CI, and runtime tests before additional prose. Keep project facts and raw evidence in the project and publish general guidance within the user's authorized scope.

The COS may choose a [Superpowers technique](SUPERPOWERS_REVIEW.md) for a named work package when a concrete acceptance criterion benefits from it. Record the decision and include it in the package brief. Routine work follows the native Fei workflow.
