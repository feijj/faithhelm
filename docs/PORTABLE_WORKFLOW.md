# Run a portable FaithHelm task

Use this workflow for an authorized deliverable in a local project. The project-local runtime lives at `.faithhelm/` and runs from the project root. The installed scripts work without the source checkout. Start a simple factual lookup with the source and answer directly.

## Write the task and brief

The lead agent is the **chief of staff (COS)**. The COS owns communication with the user, the allowed scope, assignments, dependencies, retries, review and delivery. A worker owns its assigned files or investigation and returns evidence. A separate verifier examines the evidence and checks the actual candidate. If a client lacks genuine delegation, the COS can send the prepared handoff to a separate session that you control, or arrange human review. Record the route used. One session producing the work and critiquing itself provides one self-check.

1. Create a unique task directory under `.faithhelm/tasks/` and save a `contract.md`. Include the original user words, intended use and outcome, project root, **Scope Lock** with allowed and excluded changes, named COS, authorization dependencies, work package owners, frozen inputs, delivery destination, and measurable acceptance criteria. Include source dates and hashes where they matter. State how each criterion can fail.
2. Write each worker brief with its current revision, owned paths, relevant source evidence, dependencies, expected deliverable, commands to run and form of the handoff. Workers direct scope or authority questions to the COS. Save the question, reviewed answer and resulting brief revision with the task. Have the assignee confirm what changed before relying on the new brief. User authorization governs scope changes.
3. Before each outbound COS prompt, prepare its exact UTF-8 text. Use the payload from the journal as the message field of the actual provider tool or as the text to paste in a separate session. After the send attempt, record what you observed. When sending fails or the result is uncertain, preserve that attempt and assign a new prompt ID for any retry.

## Prepare and read the prompt room

From your project root, assuming `assign.md` contains the message to send:

```sh
python3 -B .faithhelm/faithhelm.py prepare-prompt --task task-01 --id assign-w1 --to worker --file assign.md
python3 -B .faithhelm/faithhelm.py prompt-payload --task task-01 --id assign-w1
python3 -B .faithhelm/faithhelm.py room --task task-01
```

The journal retains the original bytes even if `assign.md` later changes. `prompt-payload` emits those bytes, including line endings and trailing whitespace. Use the bytes directly or redirect them to a fresh file. Shell command substitution can strip trailing newlines. Preparing a prompt or recording its outcome refreshes `.faithhelm/tasks/task-01/TEAM_CHAT.md`. The `room` command rebuilds this readable view from the journal and prints it. Identical retries preserve the saved record and rebuild the view. A changed prompt or outcome needs a new attempt ID. The project ignores `.faithhelm/tasks/` by default. Keep sensitive evidence within your authorized storage and share only what the recipient is allowed to see.

After an actual dispatch, use `record-outcome` with the appropriate `submitted`, `failed` or `unknown` state and the tool result or observation. An observed success would look like this:

```sh
python3 -B .faithhelm/faithhelm.py record-outcome --task task-01 --id assign-w1 --state submitted --observation 'Provider reported a new worker session. See local dispatch receipt.'
```

Save the original provider receipt in the project when available. The portable room records the operator's statement and checks the saved prompt's digest. Filesystem access governs who can edit the room or its underlying files. Use the [Codex native team room](https://github.com/feijj/faithhelm/blob/main/harness/docs/TEAM_ROOM.md) for ledger-backed routing and outcome records.

## Check actual evidence and deliver

1. Have the worker return actual artifact paths, versions or hashes, and a receipt with exact commands, input versions, outputs, coverage and any failures. Rerun affected checks whenever you revise the brief or the checked artifact.
2. Use the entry point that matches the real task. For code, launch and exercise the requested behavior. For a document, open or render the delivered format. For factual claims, reopen the original records and examine relevance and meaning. The installed `check` command runs the shared validators for `code-sql`, `data-reconciliation`, `research-claims` and `document-pdf`. It checks the implementation and frozen source hashes and reports the candidate hash. See `.faithhelm/CHECKS.md` for the input formats and prerequisites. The reconciliation demo shows a frozen input and a known bad result. For other tasks, use the project's own repeatable checks.
3. Give the original criteria, current brief, exact candidate, and evidence to a distinct reviewer who did not produce the artifact. Have the reviewer reopen the originals and run their own check where possible. A review receipt should identify the reviewer and actual route, candidate hash, input versions, commands and observations, then give a verdict and any unverified criteria. A machine PASS covers the checker’s bounded behavior. The reviewer covers semantics, source selection and any other acceptance criteria outside it. If review is unavailable, report independent acceptance as pending.
4. The COS checks that review covers the current version and that the allowed delivery actually exists where the user expects it. Record the approved artifact, evidence references, review verdict, and delivery location with the task. Preserve any failed attempt’s evidence. Reinforce repeatable findings in code, tests or CI and keep human judgment in the instructions where it is still needed.
