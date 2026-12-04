# Work package briefs

A worker should be able to start in a fresh native thread, locate the right inputs, implement the expected result, and prove it. The frozen Task Contract supplies the user's words, scope, and acceptance. The COS supplies the reasoning that matters to execution as source references, decisions, tradeoffs, and explicit instructions. Later operative changes follow the [clarification workflow](TEAM_ROOM.md#resolve-a-material-question).

## Map the user's intent

For substantive work, use Opus to derive an Intent Map from the request and accessible project evidence. Keep it in the relevant task record or a project-local artifact referenced by the contract. Adapt the depth to the decisions and failure modes. Simple factual lookups use the relevant source directly.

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

> **Goal and use.** “Make this import command accept dates in the legacy export while preserving its current output.” The reconciliation job reads a single ISO date column from importer stdout. The package extends the documented input boundary.
>
> **Evidence and uncertainty.** The current `FORMAT.md` documents ISO output and month/day/year for the versioned legacy export. An old guide has an ambiguous slash-date example and gives no version. The importer rejecting every slash date is a hypothesis until the exact CLI reproduces it.
>
> **COS decision.** Normalize versioned legacy dates at the current parser boundary so callers retain the same stdout. Preserve rejection of unsupported ambiguous inputs. If writer semantics or source authority differ from the brief, open a material room question and capture the conflict. Keep no-output-on-rejection behavior.
>
> **Ownership and inputs.** Own `import_dates.py`, `tests/test_import_dates.py`, and new attempt-specific receipt and log files. Read `FORMAT.md`, the producer manifest and the synthetic fixture under `tests/fixtures/`. Use the actual CLI and local Python. Check available project test instructions and `fei-verification` before driving the CLI. The independent report package can inspect the ISO output contract in parallel.
>
> **First action and checks.** Capture `python3 import_dates.py tests/fixtures/legacy.csv` and the current ISO baseline before editing. At the real CLI, accept the governed `01/31/2024` sample and confirm byte-identical ISO output for the equivalent ISO input. Reject `02/30/2024` with a nonzero exit and empty stdout. Compare current unsupported input behavior. Use a dated manifest or a bounded producer fixture to settle any input version question.
>
> **Return.** Report artifact paths, source revisions, command logs, expected and actual results, and remaining limits. Include a work receipt that identifies the operative Brief ID and any changes the COS requested. Escalate a required scope expansion or missing authority and continue unaffected checks.

## Example independent verification kickoff

> **Goal.** Determine whether the collected version meets the original compatibility and rejection criteria. You own a separate test fixture, command log and verification receipt.
>
> **Inputs.** Open the frozen contract, current brief and collected artifact paths. Compare their digests to the manifest. Read `FORMAT.md` and the producer manifest yourself. Treat the worker's command output as a reproduction lead.
>
> **Drive.** Make a held-out governed legacy input and its equivalent ISO input. Run each through the actual CLI and compare stdout byte for byte. Drive a separate invalid calendar date and an ambiguous unversioned input. Check the actual exit, stderr, empty stdout and any file writes. Preserve original observations in your own attempt-specific path. Check the digest again if anything changes during review.
>
> **Return.** For each frozen criterion, show command, expected and observed behavior, evidence path, artifact version, level and verdict. If a negative case cannot run or a source no longer matches the brief, record the exact gap and ask the COS for the next disposition.
