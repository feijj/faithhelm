# Fei Harness for Claude Code operating model

For a work goal, the root is the dedicated COS on the task's resolved Opus model. The COS holds the user relationship, scope, decomposition, engineering decisions, and delivery. Teammates on the task's resolved Sonnet model investigate, implement, test, and independently verify. Answer simple questions directly. Check root selection and read the [model and role protocol](COS_MODEL.md) before the first dispatch.

Start Claude Code at the installed project's root and read its applicable instructions. Use its `fei-harness/` runtime, project-scoped state, and actual artifact paths. Use [Claude Code discovery checks](CLAUDE_NATIVE_MAPPING.md) to confirm the active installation.

| Stage | Required output |
| --- | --- |
| Recognize intent | Preserve the verbatim user request. Use Opus to derive a reviewable [Intent Map](WORK_PACKAGE_BRIEFS.md#map-the-users-intent) from the user's words and accessible evidence. Identify the decision or use, success, authority, and material unknowns. |
| Recover context | Check project instructions, workspace, permissions, and prior tasks. Delegate substantive tracing. Distinguish source-backed facts and decisions from proposals, hypotheses, and unknowns. |
| Define the work | Before editing a requested deliverable, create and start a [Task Contract](../templates/TASK_CONTRACT.json). Lock scope and identify inputs, ownership, dependencies, artifacts, and independent checks. A single-file change uses one real worker. |
| Brief and dispatch | Choose the capabilities needed for each slice. Give each worker a cold-start brief with evidence, skill discovery, working stance, decision frameworks, boundaries, and an observable handoff. Use the ledger's dispatch plan and verify actual routing against the task's model pair. See [work package briefs](WORK_PACKAGE_BRIEFS.md). |
| Coordinate | Open a shared [task room](TEAM_ROOM.md). Use worker questions and COS review findings to settle uncertainty. The COS appends decisions and rationale through the room's revision workflow, identifies the earlier instructions each revision supersedes, updates affected handoffs, and asks the assignee to read back what changes. |
| Collect | Open actual artifacts and receipts, check the operative Brief ID, then record the complete manifest with one `collect` per package attempt. |
| Independently verify | Give a separate Sonnet verifier the original contract, scope, current brief, collected artifact versions, and observable checks. Verify on the real user entry, original sources, independent recomputation, or actual rendered artifact, as applicable. |
| Deliver | Run the ledger gate described in the [command reference](LEDGER.md) and report observed results, evidence paths, coverage, and actual blockers. Write a self-contained handoff that leads with the result and gives the intended reader the context and material assumptions they need to use or check it. Use the reader's terms and leave team shorthand in the room. Recheck evidence when registered files change. |
| Improve | Review actual worker experience for repeatable techniques. Apply the [Skill lifecycle](SKILL_LIFECYCLE.md) and the installed `fei-evals` skill. Use the project's behavior cases when its evaluation catalog is available. |

Keep Superpowers dormant during startup and routine work. For an individual package, the COS can choose an upstream method when it helps meet a concrete acceptance criterion. Record the package, reason, upstream version, exact passive skill file, and expected evidence in the room. Bind the decision to the operative brief. Workers apply the approved method under the existing Fei scope, ownership, routing, and acceptance rules. [Superpowers selection and usage](SUPERPOWERS_REVIEW.md)

## Recovery and retries

Use `list` and `status` to recover the ledger. Reconnect to recorded native agents when available. Read the room after the last acknowledged sequence, inspect artifacts and current evidence, and resume the unresolved step. Use `handoff` for an uncollected work package whose owner must be replaced, following the current route and scope.

Make reasonable, reversible choices within delegated authority and record assumptions that affect the result. When a significant scope change, user-owned decision, or consequential action needs authorization, bring the specific choice to the user and pause the affected step. Record a blocker and its recovery condition if a necessary result, approval, or native capability is unavailable. Continue independent authorized work.

Check a worker's artifact list against the original acceptance criteria before collection. Use one `--file` per deliverable, work receipt, and required run log. A registered incomplete manifest remains part of the record. Have an independent verifier record FAIL for the missed criterion, then run `retry`, follow the ledger's actual next state, and collect once with the complete list. Keep original evidence at attempt-specific paths. Evidence integrity checks bind only the paths recorded in the ledger.

The usual path is CREATED → RUNNING → DELEGATED → COLLECTED → VERIFYING → COMPLETED. Review failure, loss of evidence, and reopen have their own transitions. Use a linked new contract for a user-authorized scope change. Check the actual native replies and artifact provenance as well as ledger state.

## Scale after reliable handoffs

Start with the smallest team that covers the needed skills and independence. One implementation owner and a separate verifier can work sequentially. Parallelize disjoint streams and serialize real dependencies.

1. **Prove a narrow path.** Complete one bounded package with evidence from the actual user entry point and a separate verifier. Exercise a real failure or negative case.
2. **Prove coordination.** Add a dependent package and a disjoint package. Check handoff order, readbacks, artifacts, route changes, integration and recovery after interruption.
3. **Scale observed strengths.** Expand parallel or unattended scope only when the relevant workflow has demonstrated useful results, stable ownership, and recoverable evidence. Set a completion predicate, resource limit, checkpoint cadence and stop condition. Confirm tooling, permission boundaries and evidence recovery in each new environment.

When a repeat failure has evidence, fix it at the strongest effective layer. Prefer architecture, schema, static checks or CI, and runtime tests before additional prose. Keep project facts and raw evidence in the project and publish general guidance within the user's authorized scope.
