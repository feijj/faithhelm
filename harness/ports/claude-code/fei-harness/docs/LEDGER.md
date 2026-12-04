# Claude Code ledger

Run the ledger from an installed project root. It requires Python 3.9 or newer on a POSIX filesystem. The CLI itself uses the Python standard library. Live dispatch uses a separate Claude Code installation, an authorized provider, and access to the same project files.

```sh
ledger() { python3 -B fei-harness/tools/task_ledger.py "$@"; }
ledger --help
python3 -B -m unittest discover -s fei-harness/tests -v
```

The default task store is `fei-harness/.state/tasks`. To use a different store, pass `--store /absolute/path` before the subcommand and use the same path in every session. Each task has an authoritative `TASK-ID.json` file and the projected `TASK-ID/TEAM_CHAT.md`. Keep the store and evidence out of version control and shared distributions. Ledger calls use an advisory lock and atomic file replacement. Use a local filesystem with working file locks.

## Create and start

Use [TASK_CONTRACT.json](../templates/TASK_CONTRACT.json) as the specification. Before creating it, establish the actual COS session UUID and select the concrete worker model available from the configured provider. The contract freezes `team_protocol: "claude-code-v1"`, the COS room address, `orchestrator_session_id`, concrete `model_selection.orchestrator` and `model_selection.worker`, the user's exact request, Scope Lock, work packages, and independent criteria. Model aliases such as `opus` and `sonnet` can help identify an available current model. Record the emitted concrete ID in the contract.

`capture-observation` takes a Claude Code CLI stream or an explicitly selected local session transcript. A headless stream uses `session_id`. A local transcript uses `sessionId`. The extractor reads a matching top-level `assistant` event and takes the model and native message ID from the event's structured `message`. With `--plan-id`, it also requires a text block matching the readiness challenge for that plan. It writes selected fields and a hash of the source record, omitting conversation and tool contents.

This shell helper reads JSON values in the examples.

```sh
field() {
  python3 - "$1" "$2" <<'PY'
import json, sys
with open(sys.argv[1], encoding="utf-8") as source:
    value = json.load(source)
for key in sys.argv[2].split("."):
    value = value[key]
print(value)
PY
}
session_uuid() { python3 -c 'from uuid import uuid4; print(uuid4())'; }
umask 077
mkdir -p fei-harness/.state/evidence
evidence="$PWD/fei-harness/.state/evidence"
```

For an existing COS session, use that session's UUID and its current native transcript or stream. For a new task using a new COS session, the operator can start a dedicated session and capture the initial event.

```sh
cos_session_id=$(session_uuid)
claude -p --session-id "$cos_session_id" --model opus --tools "" \
  --output-format stream-json --verbose \
  'You are the Fei COS for this project. Reply FEI-COS-READY. The user will provide the task when this session resumes.' \
  > "$evidence/cos-start.jsonl"
ledger capture-observation "$evidence/cos-start.jsonl" --session-id "$cos_session_id" \
  > "$evidence/cos-observed.json"
field "$evidence/cos-observed.json" model
claude --resume "$cos_session_id" --model "$(field "$evidence/cos-observed.json" model)"
```

Use the resumed COS to establish the contract for the real request. Run native launch and relay commands from an ordinary terminal when Claude Code disallows nested invocations. Preserve the project's normal tool permissions. Confirm the actual COS session uses the same recorded model after resume.

Once `task-contract.json` is ready, create the task, start it, and open the room. The examples use the declared COS address `cos`.

```sh
ledger create --spec task-contract.json > "$evidence/task-created.json"
task_id=$(field "$evidence/task-created.json" task_id)
ledger start "$task_id"
ledger room-create "$task_id" --actor cos
```

## Record native prompts

Use the room recorder for each COS-to-worker or COS-to-verifier call. This helper saves exact UTF-8 text, passes the recorded text as one command argument, and records the exit status and stream path. Run it in the authorized project from an ordinary terminal. For retries or interactive delivery, follow the [room protocol](TEAM_ROOM.md#record-outgoing-cos-prompts).

```sh
send_prompt() {
  local key="$1" recipient="$2" native_tool="$3" output="$4" message="$5" code
  shift 5
  printf '%s' "$message" > "$output.prompt" || return
  journal() { python3 -B fei-harness/tools/room_prompt.py "$@"; }
  journal prepare "$task_id" --actor cos --key "$key" --recipient "$recipient" \
    --tool "$native_tool" --source "$output.prompt" || return
  journal payload "$task_id" --actor cos --key "$key" > "$output.payload.json" || return
  if python3 - "$output.payload.json" "$@" > "$output" <<'PYTHON'
import json
import os
from pathlib import Path
import sys

prompt = json.loads(Path(sys.argv[1]).read_bytes())["message"]
os.execvp("claude", ["claude", *sys.argv[2:], "--", prompt])
PYTHON
  then
    journal outcome "$task_id" --actor cos --key "$key" --state submitted \
      --result "Claude CLI exited 0. Stream saved at $output."
  else
    code=$?
    journal outcome "$task_id" --actor cos --key "$key" --state failed \
      --result "Claude CLI exited $code. Output saved at $output."
    return "$code"
  fi
}
```

Use a unique key for each logical prompt, including a new key for a revised brief. The examples below assume the first attempt.

## Confirm a worker route

The plan's agent is `fei-worker` for implementation, `fei-explorer` for read-only exploration, or `fei-verifier` for independent acceptance. The exact worker model and scope come from the frozen contract. Issue the readiness request first and keep its output at a stable path. In this example use a distinct evidence directory for each task package and attempt.

```sh
attempt="$evidence/$task_id-W1-attempt-1"
mkdir -p "$attempt"
ledger dispatch-plan "$task_id" W1 --actor cos > "$attempt/worker-plan.json"
plan_id=$(field "$attempt/worker-plan.json" plan_id)
planned_model=$(field "$attempt/worker-plan.json" invocation.model)
worker_agent=$(field "$attempt/worker-plan.json" invocation.agent)
worker_session_id=$(session_uuid)
worker_actor=worker-one

send_prompt w1-worker-ready "$worker_actor" 'claude --agent' "$attempt/worker-ready.jsonl" \
  "You are the designated FaithHelm worker. Reply with exactly FEI-ROUTE $plan_id and wait for work instructions." \
  -p --session-id "$worker_session_id" --agent "$worker_agent" --model "$planned_model" \
  --output-format stream-json --verbose --tools ""
ledger capture-observation "$attempt/worker-ready.jsonl" --session-id "$worker_session_id" \
  --plan-id "$plan_id" > "$attempt/worker-ready.json"
```

Use the receipt template or this helper to bind the declared room name to the observed session. Keep the JSON reached through the evidence paths immutable once recorded.

```sh
route_receipt() {
  python3 - "$@" <<'PY'
import json, sys
names = ("plan_id", "actor", "native_id", "orchestrator_evidence", "execution_evidence")
print(json.dumps(dict(zip(names, sys.argv[1:]))))
PY
}
route_receipt "$plan_id" "$worker_actor" "$worker_session_id" \
  "$evidence/cos-observed.json" "$attempt/worker-ready.json" > "$attempt/worker-route.json"

ledger routing-receipt "$task_id" W1 --actor cos --receipt "$attempt/worker-route.json" \
  > "$attempt/worker-routing-result.json"
field "$attempt/worker-routing-result.json" status
```

Check for `VERIFIED` before registering and assigning. `UNKNOWN` means an observation is missing. Add the missing path to the same receipt when it becomes available. `MISMATCH` returns exit 2 and records the disagreement. Use a new supported route if the model or session differs. An unavailable runtime path is a blocker for the affected work.

```sh
worker_route=$(field "$attempt/worker-routing-result.json" routing_id)
ledger room-register "$task_id" --actor cos --routing-id "$worker_route"
ledger delegate "$task_id" W1 --actor cos --worker "$worker_actor" \
  --ref "$worker_session_id" --routing-id "$worker_route"
```

## Deliver the brief, clarify, and collect

Read the operative brief from the ledger and save it at a versioned path accessible to the worker. Deliver that path and the room instructions in the next prompt to the same native session. The task, brief and evidence paths remain inside the installed project in this example.

```sh
ledger brief "$task_id" W1 > "$attempt/worker-brief-v0.txt"
brief_id=$(awk '/^Brief ID / { print $3; exit }' "$attempt/worker-brief-v0.txt")
send_prompt w1-worker-brief "$worker_actor" 'claude --resume' "$attempt/worker-run-v0.jsonl" \
  "You are $worker_actor, assigned W1 on $task_id, reporting to cos. Your Claude route, room registration and ownership are confirmed. Read $attempt/worker-brief-v0.txt and run python3 -B fei-harness/tools/task_ledger.py room-read $task_id --actor $worker_actor --after 0. Use the scope and ownership declared in that brief. For a blocking issue, record a question and return its ID to the COS. Return actual artifact and work-receipt paths and your last room cursor." \
  -p --resume "$worker_session_id" --agent "$worker_agent" --model "$planned_model" \
  --output-format stream-json --verbose
```

The operator or COS reads the result and the room after its previous cursor. A worker uses `question` with structured evidence, options and impact when an answer would change the work. The COS resolves it with `resolve-question`, records the rationale and current instructions, then calls `brief` again. A revised brief can invalidate dependent collections. Use the [question and resolution examples](TEAM_ROOM.md#resolve-a-material-question).

For a revision, store the new brief in a different file and resume `"$worker_session_id"` with the same agent and explicit model. Pass the new brief file, current Brief ID, decision event ID and the worker's previous cursor. Instruct the worker to read the room delta and run `ack-brief "$task_id" W1 --actor "$worker_actor" --brief-id "$brief_id" --note '<what changes and the first action>'` itself before proceeding. Capture the run in a fresh JSONL file. A linked reply to an ordinary room question can also be delivered through a resumed message containing its event ID. Run `room-read` to check the saved response or readback. File updates do not wake an idle Claude session.

Select the native stream for the actual work under the final brief and retain its observation. It must use the same session and model as the route but contain a different native assistant message. Register the complete artifact list, including the worker's receipt and required supporting output, in one `collect` call.

```sh
# Set worker_stream to the most recent authorized execution file for the final brief.
worker_stream="$attempt/worker-run-v0.jsonl"
ledger capture-observation "$worker_stream" --session-id "$worker_session_id" \
  > "$attempt/worker-executed.json"

# Substitute the actual work artifact and receipt paths returned by the worker.
ledger collect "$task_id" W1 --brief-id "$brief_id" \
  --execution-evidence "$attempt/worker-executed.json" \
  --file "$work_artifact" --file "$work_receipt"
```

A missing manifest entry calls for independently recorded FAIL and `retry`. Preserve the original collection and raw evidence rather than overwriting paths. After collection, the COS can inspect the artifact records and their hashes with `status`.

## Independent review and completion

Collect all packages before planning an independent review. Give a separate Claude verifier the original contract, operative brief, collected artifact manifest, acceptance criteria, full commands, and a distinct proof path. The verifier executes the actual checks. The COS reads the verifier's command results and evidence before recording the verdict. The plan includes the current Brief ID and artifact manifest hash.

```sh
ledger begin-review "$task_id" W1
ledger dispatch-plan "$task_id" W1 --actor cos --kind verifier > "$attempt/verifier-plan.json"
verify_plan=$(field "$attempt/verifier-plan.json" plan_id)
verify_model=$(field "$attempt/verifier-plan.json" invocation.model)
verify_agent=$(field "$attempt/verifier-plan.json" invocation.agent)
verify_session=$(session_uuid)
verify_actor=verifier-one

send_prompt w1-verifier-ready "$verify_actor" 'claude --agent' "$attempt/verifier-ready.jsonl" \
  "You are the independent FaithHelm verifier. Reply with exactly FEI-ROUTE $verify_plan and wait for review instructions." \
  -p --session-id "$verify_session" --agent "$verify_agent" --model "$verify_model" \
  --output-format stream-json --verbose --tools ""
ledger capture-observation "$attempt/verifier-ready.jsonl" --session-id "$verify_session" \
  --plan-id "$verify_plan" > "$attempt/verifier-ready.json"
route_receipt "$verify_plan" "$verify_actor" "$verify_session" \
  "$evidence/cos-observed.json" "$attempt/verifier-ready.json" > "$attempt/verifier-route.json"
ledger routing-receipt "$task_id" W1 --actor cos --kind verifier \
  --receipt "$attempt/verifier-route.json" > "$attempt/verifier-routing-result.json"
field "$attempt/verifier-routing-result.json" status
```

After confirming `VERIFIED`, register the verifier and deliver the review brief. Inspect `status` to supply the verifier with the collected manifest.

```sh
verify_route=$(field "$attempt/verifier-routing-result.json" routing_id)
ledger room-register "$task_id" --actor cos --routing-id "$verify_route"
ledger status "$task_id" > "$attempt/collected-status.json"
send_prompt w1-verifier-brief "$verify_actor" 'claude --resume' "$attempt/verifier-run.jsonl" \
  "You are $verify_actor. Independently verify W1 on $task_id against the original contract, current Brief ID $brief_id, and the collected artifacts in $attempt/collected-status.json. Read that snapshot and the current room. Drive the real checks separately from the worker. Preserve the outputs and report the verdict, evidence level, exact command results, proof path, and remaining gaps to cos." \
  -p --resume "$verify_session" --agent "$verify_agent" --model "$verify_model" \
  --output-format stream-json --verbose
ledger capture-observation "$attempt/verifier-run.jsonl" --session-id "$verify_session" \
  > "$attempt/verifier-executed.json"
```

Record the verdict and evidence level the COS can substantiate. This example uses a functional pass and the verifier's actual independent proof path.

```sh
ledger review "$task_id" W1 --actor cos --reviewer "$verify_actor" --routing-id "$verify_route" \
  --brief-id "$brief_id" --execution-evidence "$attempt/verifier-executed.json" \
  --verdict PASS --level FUNCTIONALLY_VERIFIED --evidence "$independent_proof"
ledger audit "$task_id"
ledger complete "$task_id"
```

Completion checks each package's PASS, required evidence level, current brief, proof and artifact hashes, and any frozen approval gates. Verification remains a separate activity. A distinct session proves neither that someone ran a claimed command nor that evidence was created independently. Use the original transcript or tool outputs and inspect the work to evaluate those claims.

## Recover without changing the contract

| Observed state | Ledger action |
| --- | --- |
| Return to a task | Use `list`, `status TASK-ID`, `audit TASK-ID`, then `room-read TASK-ID --actor cos --after SEQUENCE`. Room reads regenerate the chat file. |
| Uncollected assignment must change owner | Obtain a fresh verified route, then run `handoff TASK-ID W1 --actor cos --worker NEW_ACTOR --ref CLAUDE_UUID --routing-id ROUTE-ID --reason '…'`. Use a new room actor for a new session. |
| A source artifact or brief changed before completion | Run `retry TASK-ID W1` against the stale package, then collect the current artifact and execution evidence. Refresh downstream packages whose recorded inputs changed. |
| Worker routing or execution observation changed | Retry, verify a current route, and delegate a new attempt with fresh evidence. |
| Independent proof changed before completion | Retry the package and record a new review with separate current proof. |
| Independent review failed or was inconclusive | The verdict remains in history. Use `retry TASK-ID W1`, then plan, register and collect a new attempt. |
| A completed task lost evidence or collected files changed | `audit` exits 2 with stale package reasons. Use `reopen TASK-ID --reason '…'` and follow the resulting state. |
| Authorized change to Scope Lock | Create a linked task using `scope_change.parent_task_id`, `authorization_ref`, and `summary`, along with a new frozen contract. |
| An external dependency temporarily blocks work | `block TASK-ID --reason '…'` records the issue. Use `resume TASK-ID` when that dependency is restored. |

Keep prior attempts' manifests, results, and evidence. If a command errors after a write, inspect the authoritative task and room cursor before repeating the operation. For room posts, repeat the same idempotency key and content.

## Evidence limits

This route checks structured model and session observations for standalone Claude Code CLI sessions. Console labels, model aliases, top-level prompt text and Agent or Team names cannot substitute for native metadata. The role name and task ownership are declared by the plan and launch command. Capture role loading or actual tools separately when they affect acceptance. A resumed-session observation checks the captured reply's model and session. It leaves other turns, actual permissions, backend execution, and human ownership to their own checks.

Local evidence depends on the caller using the original Claude output and preserving the project files. The ledger cannot cryptographically authenticate a record or a room actor. Sessions need project-approved file access. Use native messages or explicitly resume Claude sessions to deliver context. The ledger records exchanges and waits without sending transport messages. Local synthetic tests exercise the same CLI and gates without launching Claude, and provide no evidence of live model behavior.

References. [Claude Code CLI reference](https://code.claude.com/docs/en/cli-reference), [structured stream output](https://code.claude.com/docs/en/headless), [native assistant and session message format](https://code.claude.com/docs/en/agent-sdk/typescript).
