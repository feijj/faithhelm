# Shared task room

The COS opens one durable room for each `team_protocol: 2` task. The ledger generates `TEAM_CHAT.md` and automatically refreshes it as members record messages, resolve questions, and acknowledge revised briefs. The Markdown is a readable view of the ledger's durable records. Every registered member can read the shared record, including entries with a named recipient. Native messaging delivers notifications in the client, while the file shows the conversation recorded in the room.

| Participant | May post | Holds authority for |
| --- | --- | --- |
| Registered worker or verifier | Observation, status, question, answer | Existing package work and local decisions permitted by its brief |
| COS | Observation, status, question, answer, decision, dispatch | Assignments, handoffs, dependency resolution, and execution decisions within the user's authorization |

A peer report can alert another member to new facts or request information. Route authority or workflow changes to the COS. Use an ordinary room post for coordination. Use [the clarification actions](#resolve-a-material-question) to change a worker's operative instructions. Keep independent authorized work moving while the affected dependency waits. User authorization and access continue to govern the task.

## Find the team chat

Open `TEAM_CHAT.md` in the task directory. The COS shares a clickable absolute path with the user when opening the room and again in the final handoff. Reopen or reload the same file to see later entries.

| Runtime | File from the project root |
| --- | --- |
| Project-local harness | `harness/.state/tasks/TASK-ID/TEAM_CHAT.md` |
| Installed harness in a project without a local runtime | `.fei-harness/tasks/TASK-ID/TEAM_CHAT.md` |
| Local ledger with `--store /path/to/store` | `/path/to/store/TASK-ID/TEAM_CHAT.md` |

Use the ledger that owns the task and keep the same store during recovery. `room-create` and `room-read` report the absolute `chat_path`. The installed launcher scopes its store by `--project-root`. The local ledger accepts an explicit `--store`.

## Start and use the room

Run the commands against the same target task store. In examples, `task_ledger.py` stands for `python3 -B harness/tools/task_ledger.py`; use the absolute runtime path and `--project-root` in a project with the global runtime.

```sh
task_ledger.py room-create TASK-ID --actor /root
task_ledger.py room-register TASK-ID --actor /root --routing-id ROUTE-ID
task_ledger.py room-read TASK-ID --actor /root --after 0
```

The COS registers each real member from a current verified routing receipt. Include task ID, actual native member identity, CLI and store location, known members and roles, and first read position when starting a package. If routing or registration happens after spawn, send the details in a native follow-up. Read the room at startup, before consuming a cross-package input or making a handoff, after a wake-up, and before reporting final findings. Read incrementally with `--after` and the last seen sequence. Checkpoints replace repeated unchanged progress reports.

Record work-affecting messages in the room before sending a native notification. The rule covers peer exchanges, findings that affect a dependency, handoffs, actionable questions and answers, and COS decisions. Include the affected package or interface, evidence pointer, and decision needed if any. Use a key unique to the logical post and reuse it on retry. Use native direct messages to alert the recipient with the room sequence or event ID. Address the COS for authority requests and blockers requiring a decision.

```sh
task_ledger.py room-post TASK-ID --actor /root/w1 --kind observation \
  --topic first-manifest --text 'The initial manifest lacks the required work receipt. Attempt 1 is preserved. I can stage a new receipt after COS schedules retry.' \
  --key w1-first-manifest --recipient /root --ref harness/evidence/collect-retry-cli.log

task_ledger.py room-post TASK-ID --actor /root --kind decision \
  --topic first-manifest --text 'Preserve attempt 1. Record independent FAIL on its missing receipt before opening a retry. W2 may finish the docs in parallel.' \
  --key cos-first-manifest --ref TASK-ID/W1
```

The chat shows a directed question as waiting on its recipient. The requested member answers with the question's event ID in `--reply-to`. Read the ID from the post result or `room-read`. Sending a native response alerts the recipient after the answer is recorded.

```sh
task_ledger.py room-post TASK-ID --actor /root/w1 --kind question \
  --topic export-columns --recipient /root/w2 --text 'Which export column contains the reference ID?' \
  --key w1-export-columns

task_ledger.py room-post TASK-ID --actor /root/w2 --kind answer \
  --topic export-columns --reply-to QUESTION-EVENT-ID --text 'The current manifest names reference_id.' \
  --key w2-export-columns --ref manifests/export.json
```

Keep secrets, private source content, and unnecessary personal data out of both channels. Reference evidence through paths the other member may already access. When native peer delivery is unavailable, the COS can alert the recipient through an available native route using the original room event ID. Record unavailable native delivery if acceptance depends on observing it.

If a member cannot post because registration or write access is missing, they can send an urgent factual report to the COS over native messaging. Before the team acts on the report, the COS records it under their own identity with the source, intended recipient, and access limitation. Restore posting access so the member can send their own linked answer or brief acknowledgement. A relayed report preserves the source and the circumstances of delivery.

## Record COS native prompts

Record every COS native `message` to a teammate before the call. This includes the first worker or verifier spawn, a readiness signal, follow-ups, corrections, questions, and brief revision notifications. Use the actual COS address and the recipient's canonical native path. For a spawn, use the planned path formed from the COS address and native `task_name`. The first prompt can be recorded before the agent exists or joins the room. Keep structured questions, brief revisions, routing receipts, and readbacks in their normal ledger workflows.

Open the room with the ledger that owns the task. Write the exact prompt once to a project-local UTF-8 file. Use `python3 -B harness/tools/room_prompt.py` for a local runtime, or `python3 -B "$fei_runtime/tools/room_prompt.py" --project-root "$fei_project"` with the installed runtime. Both respect the corresponding project's default store. For an explicitly selected store, put `--store /absolute/path` before the subcommand.

```sh
room_prompt.py prepare TASK-ID --actor /root --key w1-kickoff \
  --recipient /root/maker --tool spawn_agent --source /path/to/kickoff.txt
room_prompt.py payload TASK-ID --actor /root --key w1-kickoff
```

Copy the returned JSON `message` value into the corresponding native tool call with the planned native arguments. Do not rephrase or append a room pointer after preparation. If the recipient needs a pointer, include it in the source file before preparing. `prepare` records the exact body in the room journal and refreshes `TEAM_CHAT.md` before returning. `payload` reads the journal, so edits to the original source file cannot alter the text used for dispatch.

The chat quotes the complete body with its normal Markdown escaping and line formatting, and gives the UTF-8 byte count and SHA-256. Use `payload --raw` or the event's `text` in `room-read` JSON to compare exact bytes, including original line endings and trailing whitespace.

After the native call returns, immediately append an outcome with a short observation from its response. Use `submitted` when the call returns success and `failed` when the call explicitly rejects the submission. Include the returned native path or failure detail when available. `submitted` records the tool's acknowledgement. Verify recipient readback, model selection, and registration through the existing workflows when required.

```sh
room_prompt.py outcome TASK-ID --actor /root --key w1-kickoff \
  --state submitted --result 'spawn_agent returned /root/maker.'
```

If the process stops before an outcome is recorded, the room shows `prepared` only. Review the native result or recover the turn before deciding whether to submit. A missing or ambiguous response cannot establish failure. Repeating a recorder command with the same fields is idempotent. After a recorded failure, reuse the key and add `--attempt 2` to all commands for the next send of the same prompt. Give changed wording, tool, or recipient a new key. Inspect any recorded body as raw UTF-8 with `payload --raw`, including its original line endings and trailing whitespace. The companion records and retrieves the payload locally. The COS still calls the native tools and records their observed results.

## Resolve a material question

A registered assignee raises a question when a missing decision can change their method, result, or acceptance. The COS may use the same `question` action in its own name when it finds a discrepancy in review. Give the exact decision needed, blocking impact, evidence and its status, and actionable options with tradeoffs. Mark a question blocking when the affected work or acceptance depends on its answer. State which authorized work can continue. Routine local choices delegated in the brief can proceed with assumptions recorded in the work receipt.

The COS reads the current brief and source evidence before replying. Choose the response by what would settle the uncertainty.

| Question | COS response and change to execution |
| --- | --- |
| Source conflict or terminology | Inspect the originals and identify what governs. Give the applicable source, definition and version, or mark the conflict unresolved. Update the instruction and any downstream assumption that used the old interpretation. |
| Empirical uncertainty | Assign a bounded check with input, method, deciding observation, and stop condition. State what may proceed and what waits. Revisit the choice after the result. Preserve a conditional branch when evidence is unavailable. |
| Framework or tradeoff | Explain how the alternatives affect the user's decision or acceptance. Select the approach within authority, identify a known limitation, and state the action and acceptance consequence. |
| Dependency or obsolete artifact | Point to the controlling artifact and version, identify affected consumers, and state what to replace and recheck. Preserve previous outputs and proofs through retry. |
| User-owned preference, scope, or permission | Present the concrete choice and material consequence to the user when the answer is necessary. Work can continue on authorized independent slices. For authorized scope changes, create a new linked contract with `scope_change` containing `parent_task_id`, `authorization_ref`, and `summary`. |

Record the decision, evidence or unresolved assumptions, rationale, and observable changed instructions. Identify any prior instruction it supersedes and name the affected artifacts, dependencies, and new validation action supporting the original criteria. One answer can select a bounded probe and the next can act on its evidence. Repeat while an unresolved material decision affects delivery. Stop coaching when the assignee can act and produce the required evidence, or when a blocker requires outside input. A closed question establishes a recorded decision. The worker's readback and artifact show whether they understood and applied it.

### Version and acknowledge the instructions

Use the same store, task, package, and declared actor identities throughout. `brief` renders the frozen baseline and the ordered operative changes, including the current Brief ID. Use the actual Brief ID in the commands below.

```sh
task_ledger.py brief TASK-ID W1
task_ledger.py question TASK-ID W1 --actor /root/w1 --key csv-format-conflict --payload question.json
task_ledger.py resolve-question TASK-ID W1 --actor /root --question-id QUESTION-ID \
  --brief-id PRIOR-BRIEF-ID --payload answer.json
task_ledger.py brief TASK-ID W1
task_ledger.py ack-brief TASK-ID W1 --actor /root/w1 --brief-id CURRENT-BRIEF-ID \
  --note 'Use the current export guide for slash ordering. Keep ambiguous input out of the write path.'
```

Example `question.json` using a synthetic date import:

```json
{
  "question": "Which guide governs ambiguous slash dates in the legacy export?",
  "blocking": true,
  "evidence": [
    {"status": "fact", "source": "FORMAT.md#legacy-export", "claim": "The current export guide defines month/day/year."},
    {"status": "fact", "source": "fixtures/old-readme.md", "claim": "An older example uses an unlabeled ambiguous slash date."}
  ],
  "options": [
    {"id": "guide", "approach": "Apply the current guide to the specified export only", "tradeoff": "Ambiguous unversioned exports remain unresolved."},
    {"id": "investigate", "approach": "Trace exporter metadata for both versions", "tradeoff": "May settle older exports, at the cost of deferring the compatibility patch."}
  ],
  "impact": "Date ordering affects the meaning of imported values and the downstream compatibility check. ISO baseline verification can continue."
}
```

Example `answer.json` after the COS checks the governing source:

```json
{
  "selected_option": "guide",
  "answer": "Use the current guide for the specified export and keep existing rejection of ambiguous unversioned inputs.",
  "rationale": "The exporter manifest names the current format version. The unlabeled example gives no version or authority for the current caller.",
  "instructions": [
    {"kind": "evidence", "text": "Cite FORMAT.md#legacy-export and the version in the exporter manifest."},
    {"kind": "method", "text": "Through the real CLI, check one unambiguous legacy row and verify rejected unversioned input emits no rows."}
  ],
  "scope": "within_scope"
}
```

After a revision, notify affected assignees with the question or room event and current brief pointer. Declared downstream dependencies receive their own dependency-refresh revisions. The chat shows the COS's recorded decision and rationale, plus the assignees whose revised briefs need acknowledgement. Each affected assignee reads its own effective brief and runs `ack-brief` with a note explaining what changed and their next action. The ledger binds the acknowledgement to that assignee, native run, attempt, and Brief ID. Ordinary room posts and native notifications establish communication. Use the acknowledgement command to record an assignee's readback. A stale answer target requires rereading the current brief and reassessing the decision.

Resolve blocking questions before affected collection or acceptance. When `status` shows an affected package under `stale_packages` with reason `brief`, retain old evidence paths and run `retry TASK-ID W1` for that package. Follow the resulting live dispatch and acknowledgement state. Bind new `collect` and `review` to the latest `--brief-id`. After current collection, prepare verifier routing with `dispatch-plan TASK-ID W1 --actor /root --kind verifier`. A revised plan includes the Brief ID and collection hash. Use distinct current work receipts and independent proofs tied to actual artifact versions. A renamed copy of earlier proof still has its earlier content. Legacy work without revisions keeps its existing workflow.

## Recovery and limits

Recover with the same task ID, project, store, and actual recorded member identities. Run `room-read` as a registered member to recreate an older room's missing or stale `TEAM_CHAT.md` from its existing records. Read after the last known sequence and confirm order and state from `status`. Earlier posts stay visible. Directed wait and answer status comes from explicit event links and structured question records. Keep the original dispatch and review receipts. COS decisions and routing come from the task's actual commands and receipts. A prose message about a dispatch is coordination evidence.

Room membership and writer kinds are ledger checks over declared identities on the local filesystem. A process with write access or a caller supplying another member's identity can bypass that trust assumption. Native agent identity and model metadata deserve separate evidence. A room provides no confidentiality between registered members, no authentication service, no liveness guarantee, and no automatic change to native permissions.
