# Model selection and session routing

| Responsibility | Claude Code selection | Ledger role |
| --- | --- | --- |
| COS in the main session | `opus` for intent, decisions, coordination and delivery | Actual declared COS actor |
| Read-only original evidence and code tracing | `fei-explorer`, `sonnet` | `evidence_explorer` |
| Implementation and reproducible checks | `fei-worker`, `sonnet` | `execution_worker` |
| Independent acceptance | `fei-verifier`, `sonnet` | `independent_verifier` |

## Start with the current families

Start the COS at the installed project's root with `claude --model opus` or select Opus in `/model`. Claude Code's family aliases select current models on the configured provider and can be affected by provider configuration and policy. Observe the concrete model IDs used for assistant turns. Use the current COS transcript or stream and a small Sonnet probe in a separate session before opening the task. Local Claude transcripts normally live under `~/.claude/projects/`. Select the transcript for the actual COS session and use its UUID. Check the models are in the intended Opus and Sonnet families. Freeze those concrete IDs and the actual COS session UUID in the [contract](../templates/TASK_CONTRACT.json). For active work use the recorded pair, including retries. Resolve current aliases again for a fresh task. [Claude model configuration](https://code.claude.com/docs/en/model-config) · [Local transcript storage](https://code.claude.com/docs/en/data-usage)

The recorded model values define the task's expected route. Each package then needs separate evidence of actual selection. The ledger checks observed values against the frozen contract. Selection strings identify by client observation and do not authenticate a backend model.

## Stable CLI dispatch

Use real CLI sessions at the project root with shared access to the task store and relevant evidence. Keep the session UUID returned by the native CLI. As COS, record your own current assistant model from the actual Claude session transcript or stream. Keep the private native source local. Extract a minimal immutable observation with the ledger.

Set shell variables to the concrete task, session and file values. Put JSON and raw logs in an attempt-specific local evidence directory. Copy the example contract, fill it with the actual task, and read the task ID from `create`. The [ledger reference](LEDGER.md) lists the CLI flags.

```sh
ledger() { python3 -B fei-harness/tools/task_ledger.py "$@"; }
ledger capture-observation "$cos_source" --session-id "$cos_session_id" > "$cos_observation"
ledger create --spec "$task_contract"
# Set task_id from the task_id field before continuing.
ledger start "$task_id"
ledger room-create "$task_id" --actor cos
ledger dispatch-plan "$task_id" W1 --actor cos > "$dispatch_plan"
# Read plan_id, invocation.agent and invocation.model from the JSON.
claude -p --agent "$planned_agent" --model "$planned_model" \
  --tools "" --output-format stream-json --verbose -- \
  "Reply with exactly FEI-ROUTE $plan_id and wait for work instructions." > "$readiness_stream"
# Read the Claude session UUID from the actual stream.
ledger capture-observation "$readiness_stream" --session-id "$worker_session_id" \
  --plan-id "$plan_id" > "$readiness_observation"
# Fill ROUTING_RECEIPT.json with these observed values and actual paths.
ledger routing-receipt "$task_id" W1 --actor cos --receipt "$route_receipt"
ledger room-register "$task_id" --actor cos --routing-id "$route_id"
ledger delegate "$task_id" W1 --actor cos --routing-id "$route_id" \
  --worker worker-one --ref "$worker_session_id"
ledger brief "$task_id" W1 > "$current_brief"
claude -p --resume "$worker_session_id" --agent "$planned_agent" --model "$planned_model" \
  --output-format stream-json --verbose "$worker_kickoff" > "$execution_stream"
ledger capture-observation "$execution_stream" --session-id "$worker_session_id" \
  > "$execution_observation"
```

The kickoff names the current brief and says which package to execute. Include its exact text or an accessible absolute file, the original request and scope, applicable rules and skills, declared actor, store and room path, read cursor, and relevant dependencies. Tell the registered worker to read the room and acknowledge any revised brief before continuing. If the run stops for a question, resume the same UUID with the COS's recorded resolution and the current brief. Keep each raw stream and observation at its own path. Collect the real outputs with the current Brief ID and an execution observation from the same routed session. The readiness reply verifies preparation. A distinct actual Claude turn establishes resumed execution metadata. [Claude CLI reference](https://code.claude.com/docs/en/cli-reference)

Start a new verifier session with `dispatch-plan ... --kind verifier` after beginning review. Perform the readiness route for that plan, use `routing-receipt ... --kind verifier` and register the verifier. Give it the frozen acceptance, current brief, artifact versions and ownership boundaries, then resume and capture its own execution observation. `review` and `collect` both bind the current `--brief-id` and require `--execution-evidence` from the corresponding execution session. Keep the same actor and UUID on each package attempt.

For a read-only explorer package, keep the readiness route and set explicit built-in tool limits on the execution resume. CLI sessions started with `--agent` can expose a broader tool set than the role frontmatter.

```sh
claude -p --resume "$worker_session_id" --agent fei-explorer --model "$planned_model" \
  --tools Read,Glob,Grep --strict-mcp-config --mcp-config '{"mcpServers":{}}' \
  --output-format stream-json --verbose -- "$worker_kickoff" > "$execution_stream"
```

Confirm the effective tool set and apply any required sandbox and policy. The explorer returns findings to the COS, who records the output with its source session and provenance.

## Evidence, alternate transports, and permissions

For a missing observation, record the gap and restore access or route a new real session. When the observed model or session conflicts, preserve the old evidence and stop affected work before giving permission to edit. Do not infer a concrete model from the alias, a prompt, or an agent declaration. Follow the actual ledger state when replacing a route.

Named agents may also run through Claude Code's Agent tool. Agent Teams is an experimental coordination option. A task row, agent name, team ID, or message is useful for coordination. Strict closure uses the supported CLI session observations and receipts regardless of how participants notify each other. See [native capabilities](CLAUDE_NATIVE_MAPPING.md).

The caller grants tool permissions through Claude Code and the actual environment. Use an appropriately restricted context for source inspection and separate ownership for writers and verifiers. Retain actual commands and evidence. Session UUIDs, local files, and CLI actor strings are trust inputs for a local workflow, with no trusted external identity, attestation, or model-usage telemetry.
