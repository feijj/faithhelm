# FaithHelm Codex operating model

For a work goal, the root is the dedicated COS on the task's resolved Astra model. The COS holds the user relationship, scope, decomposition, engineering decisions, and delivery. Teammates on the task's resolved Sol model investigate, implement, test, and independently verify. Answer simple questions directly. Check root selection and read the [model and role protocol](COS_MODEL.md) before the first dispatch.

Identify the actual project root. Use its local harness where present. Otherwise use `${CODEX_HOME:-$HOME/.codex}/fei-harness` with the target project's ledger and artifact paths. Follow [installation and recovery](../README.md).

| Stage | Required output |
| --- | --- |
| Recognize intent | Preserve the verbatim user request. Use Astra to derive a reviewable [Intent Map](WORK_PACKAGE_BRIEFS.md#map-the-users-intent) from the user's words and accessible evidence. Identify the decision or use, success, authority, and material unknowns. |
| Recover context | Check project instructions, workspace, permissions, and prior tasks. Delegate substantive tracing. Distinguish source-backed facts and decisions from proposals, hypotheses, and unknowns. |
| Define the work | Before editing a requested deliverable, create and start a [Task Contract](../templates/TASK_CONTRACT.json). Lock scope and identify inputs, ownership, dependencies, artifacts, and independent checks. A single-file change uses one real worker. |
| Brief and dispatch | Choose the capabilities needed for each slice. Give each worker a cold-start brief with evidence, skill discovery, working stance, decision frameworks, boundaries, and an observable handoff. Use the ledger's dispatch plan and verify actual routing against the task's model pair. See [work package briefs](WORK_PACKAGE_BRIEFS.md). |
| Coordinate | Open a shared [task room](TEAM_ROOM.md). Use worker questions and COS review findings to settle uncertainty. The COS appends decisions and rationale through the room's revision workflow, identifies the earlier instructions each revision supersedes, updates affected handoffs, and asks the assignee to read back what changes. |
| Collect | Open actual artifacts and receipts, check the operative Brief ID, then record the complete manifest with one `collect` per package attempt. |
| Independently verify | Give a separate Sol verifier the original contract, scope, current brief, collected artifact versions, and observable checks. Verify on the real user entry, original sources, independent recomputation, or actual rendered artifact, as applicable. |
| Deliver | Run the ledger gate and report observed results, evidence paths, coverage, and actual blockers. Write a self-contained handoff that leads with the result and gives the intended reader the context and material assumptions they need to use or check it. Use the reader's terms and leave team shorthand in the room. Recheck evidence when registered files change. |
| Improve | Review actual worker experience for repeatable techniques. Apply the [Skill lifecycle](SKILL_LIFECYCLE.md) and the installed `fei-evals` skill. Use the project's behavior cases when its evaluation catalog is available. |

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
