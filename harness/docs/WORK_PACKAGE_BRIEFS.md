# Work package briefs

A worker should be able to start in a fresh native thread, locate the right inputs, implement the expected result, and prove it. The frozen Task Contract supplies the user's words, scope, and acceptance. The COS supplies the reasoning that matters to execution as source references, decisions, tradeoffs, and explicit instructions. Later operative changes follow the [clarification workflow](TEAM_ROOM.md#resolve-a-material-question).

## Map the user's intent

For substantive work, use Astra to derive an Intent Map from the request and accessible project evidence. Keep it in the relevant task record or a project-local artifact referenced by the contract. Adapt the depth to the decisions and failure modes. Simple factual lookups use the relevant source directly.

| Record | What the COS resolves |
| --- | --- |
| Requested outcome and intended use | Preserve the user's words. Identify the consumer, decision or workflow, requested result, and observable completion. Label an inferred audience or preference as an assumption. |
| Authority and limits | Distinguish explicit user requirements, accepted project decisions, reversible choices delegated to the COS, and decisions reserved to the user. Identify authorized reads, writes, and external actions. |
| Evidence and uncertainty | For material claims, name the source, version and access. Mark each as an observed fact, confirmed decision, hypothesis, conflict, or unknown. Identify what evidence would change a decision. |
| Work and dependencies | Map each part of the goal to an owned artifact, required expertise, available capabilities, and the input and version that unlock it. Start independent work while an evidence-dependent slice waits. |
| Acceptance | Translate the user's success into an observable check per material promise. Name the actual entry point or source, failure condition, artifacts, and independent acceptance. |

For example, “accept the old export too” can imply two real input paths and one stable output schema when the project confirms that downstream consumers expect a single ISO column. A slash date's order comes from the versioned input spec or a bounded probe. A new locale policy requires a user decision if the authorization leaves that choice open and it would change accepted inputs. These distinctions change what the worker does and what the verifier checks.

## Build the brief

1. **Begin with the outcome and use.** Explain who consumes the result, which entry point or decision it serves, and what observable change they need. For material written on the user's behalf, say what the reader already knows and which facts, definitions, or sources they need to understand and act on it. Identify the package's specific slice. Preserve the user's original words and the Scope Lock.
2. **Ground the decision.** Locate the original code, records, reproducible failure, or data version. Record each fact or confirmed decision with a source and each hypothesis or unknown with a way to test it. If the relevant inputs or mechanics are unknown, dispatch a read-only exploration package first. A summary or worker report can point to a source.
3. **Lead at the interface.** Record decisions and why they matter to a caller or operations. Name the entry points, owning modules, types or data shapes, error and retry semantics, authorized writes, and concurrent access where they matter. For a design fork that evidence can settle, give a bounded probe, comparison criteria, and an artifact to bring back. Keep product or preference choices within the user's authorization.
4. **Divide by ownership and dependencies.** Assign an owner to every writable path or artifact. Identify what must be ready first, the prerequisite's exact artifact or state, and what can proceed independently. Resolve a shared write through isolation or a sequence that names the dependency. Tell the worker how to detect a conflict and who decides.
5. **Specify the method where it affects the result.** Provide the [worker profile](#write-a-worker-profile) and first reproducible check. Include the failure paths that could produce a misleading pass. For a narrow edit, identify the passage and requested change. Preserve the author's wording and claims outside that change, and flag any linked correction that needs authorization. Keep procedural detail tied to an actual decision, interface, or acceptance check.
6. **Name the return contract.** Give exact deliverable and evidence paths, commands or observable actions, explicit pass or fail output, expected side effects, relevant negative cases, and what to retain if a run fails. State when to report status, escalate, or stop. Include one [work receipt](../templates/WORK_RECEIPT.md) with each implementation and one [verification receipt](../templates/VERIFICATION_RECEIPT.md) per independent review.

Where integration depends on a changed input or decision, use a small checkpoint before expensive work. Have the worker show the affected section, calculation, or representative output with its current source before rebuilding the whole artifact. Recompute decisive cross-package values from their inputs, carry their assumptions and uncertainty forward, and check the final summary against the actual sections or outputs.

Use `brief TASK-ID W1` to render the frozen scope and `dispatch-plan` to retrieve the current native arguments. Name the actual COS address and worker role. Tell the worker to execute its package and leave task lifecycle and agent dispatch with the COS. Include the actual project directory, applicable instruction and skill pointers, available access, team channel details, and live dependency updates in the kickoff. The worker can read long inputs at their versioned paths. If model uncertainty warrants a readiness handoff, have the worker open its read-only inputs while the COS verifies and registers the route. State who sends the explicit go-ahead for writes. Do not create a wait cycle where the COS expects a write before registration. A brief is ready when every material choice or boundary has a concrete instruction, test, or explicitly delegated decision. Judge depth by how much guesswork it removes. Ask for a reviewable account of choices, observed evidence, and tradeoffs. Private reasoning is outside the return contract.

## Write a worker profile

Give the assignee observable expertise and working behavior tied to their package. Enter these fields under `brief_plan.worker_profile` in the [Task Contract example](../templates/TASK_CONTRACT.json).

| Field | Specify | Date-import example |
| --- | --- | --- |
| `capabilities` | A capability and a check showing it matters in execution. Verify access or delegate a bounded probe if the route's capabilities are uncertain. | Trace the format contract from fixture to stdout. Show both accepted inputs produce equal normalized rows through the CLI. |
| `skill_discovery` | The capability to look for, where to look in the actual environment, and how it will be used. List a confirmed path separately under `skills`. | Inspect discovered project and Fei verification skills. Read the applicable entry and use its test and receipt approach to capture the real CLI. |
| `working_stance` | Concrete behavior under uncertainty, disagreement, or pressure. | Be skeptical of unlabeled examples. Preserve conflicting evidence and flag ambiguity before accepting extra formats. |
| `frameworks` | A comparison, decision, or analysis framework and the decision it supports. | Use source precedence and a compatibility matrix covering legacy input, new input, invalid input, and stdout compatibility. |
| `decision_boundaries` | What the worker may decide and the conditions that go back to the COS. | Choose the local parser implementation. Escalate changes to supported locales or existing caller behavior. |

Check the actual installed or repository-provided skill, read the relevant guidance, and record what the worker applied. If an important capability has no suitable skill, give the worker a brief task-specific checklist or method tied to its evidence and return criteria. A reusable skill candidate follows the [Skill lifecycle](SKILL_LIFECYCLE.md) and its independent evaluation before promotion. A role supplies responsibilities. Capability is evidenced by access, demonstrated method, and the actual contribution.

## Example implementation brief

This example uses synthetic records for a date-import CLI. Adapt file locations and commands to the actual contract and checkout.

> **Goal and use.** Repair the completion workflow used by a COS after a worker hands back a date-import patch. A worker acknowledgement, one source file, or a reused review log must never stand in for the full frozen acceptance. Preserve recovery when the first manifest is incomplete.
>
> **Evidence and open question.** Generate the missing-receipt control from the supplied smoke test and trace `collect`, `review`, `retry`, and `complete` in `harness/tools/task_ledger.py`. Confirm in a new temporary store which transition the first failing command reaches. Treat the assumption that failed collection rewrites the task as a hypothesis until pre/post state proves it.
>
> **COS decision.** Preserve attempt 1's manifest and failure evidence. Use a new attempt for correction because overwriting attempt 1 would remove the history used to justify the retry. Keep the contract and Scope ID stable. Compare proof to the current contribution bundle by path and content. A renamed byte-identical log must still be rejected as independent proof. Keep old contracts recoverable through their existing CLI states.
>
> **Ownership and inputs.** Own the ledger's collection/review transition and targeted regression in `harness/tests/test_task_ledger.py`. Use the original CLI with a fresh `--store` under a temporary directory and synthetic text artifacts. Read `harness/docs/OPERATING_MODEL.md` for the acceptance flow and `fei-verification` for evidence. The docs owner works in parallel. Send interface observations and accept ownership changes only from the COS.
>
> **Execution.** Reproduce the bad manifest before changes. Demonstrate the difference between a worker handoff, actual collection, and verifier judgement. Register FAIL for the missed obligation, then `retry`. Use separate attempt paths for contributions and for independent verifier logs. Enforce checks at ledger transitions so custom callers get the same result. Keep CLI spellings and legacy recovery behavior. Choose a local refactor only if it does not change those observable contracts.
>
> **Checks and stops.** Run `python3 -B -m unittest discover -s harness/tests -v` and `python3 -B harness/tools/smoke_test.py`. Exercise the real CLI in distinct processes. Attempt 1 has no work receipt and fails independent acceptance. Verify its manifest and evidence remain readable after retry. Attempt 2 lists the actual patch, work receipt, and its run log in one `collect`. Use one acceptance attempt with a byte-identical copy of contributing evidence and require rejection. With genuine independent evidence, require `audit` to succeed and report effective state COMPLETED. After changing one registered artifact, require `audit` exit 2 and an invalidated receipt. Save commands, exit codes, and state excerpts in `harness/evidence/collect-retry-cli.log`. Stop on a reproducible interface conflict outside the owned files and ask COS to resolve it. Continue unaffected checks.
>
> **Return.** Return changed files, a work receipt with commands, expected and observed states, the raw log path, the rationale for any implementation choice that matters to callers, and unresolved coverage. Post the failed-manifest finding to the room as soon as another package could depend on it.

## Example independent verification kickoff

> **Goal.** Judge whether the COS can handle an incomplete first collection and close only after receiving an independent proof for the complete current attempt.
>
> **Inputs.** Open the frozen task contract, its Scope ID, the actual manifest paths and digests, and the worker's CLI log. Use an independent temporary store and fresh artifact paths. Read `fei-verification`. Treat the worker log as a reproduction lead.
>
> **Method and checks.** Run `python3 -B harness/tools/smoke_test.py` from the exact artifact checkout. Rerun the incomplete-to-complete two-attempt journey with your own synthetic files. Capture the first rejection or independent failure, the distinct retry manifest, and the final successful audit. Independently check that a renamed copy of the contributing bundle cannot establish verification. Compare the reviewed artifact digests to the manifest. If any artifact has changed or the required negative control is unreachable, retain the observation and give a bounded verdict.
>
> **Authority and return.** You own the verification receipt and independent raw logs. Send a room question to COS if the artifact digest or access differs. Report each frozen criterion with command, expected versus observed, artifact version, evidence path, observed coverage, and verdict. Leave any implementation fix and task closure with COS.
