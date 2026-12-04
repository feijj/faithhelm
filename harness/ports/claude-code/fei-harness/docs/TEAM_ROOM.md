# Shared task room

The COS opens one durable room for each `team_protocol: claude-code-v1` task. The ledger generates `TEAM_CHAT.md` and automatically refreshes it as members record messages, resolve questions, and acknowledge revised briefs. The Markdown is a readable view of the ledger's durable records. Every registered member can read the shared record, including entries with a named recipient. The file reflects recorded coordination. Members can use a supported native message or the COS can resume the recipient's session with the event ID when it needs attention.

| Participant | May post | Holds authority for |
| --- | --- | --- |
| Registered worker or verifier | Observation, status, question, answer | Existing package work and local decisions permitted by its brief |
| COS | Observation, status, question, answer, decision, dispatch | Assignments, handoffs, dependency resolution, and execution decisions within the user's authorization |

A peer report can alert another member to new facts or request information. Route authority or workflow changes to the COS. Use an ordinary room post for coordination. Use [the clarification actions](#resolve-a-material-question) to change a worker's operative instructions. Keep independent authorized work moving while the affected dependency waits. User authorization and access continue to govern the task.

## Find the team chat

Open `TEAM_CHAT.md` in the task directory. The COS shares a clickable absolute path with the user when opening the room and again in the final handoff. Reopen or reload the same file to see later entries.

| Runtime | File from the project root |
| --- | --- |
| Project-local harness | `fei-harness/.state/tasks/TASK-ID/TEAM_CHAT.md` |
| Explicit `--store /path/to/store` | `/path/to/store/TASK-ID/TEAM_CHAT.md` |

Use the ledger that owns the task and keep the same store during recovery. `room-create` and `room-read` report the absolute `chat_path`. The ledger accepts an explicit `--store`. Give all participants the same absolute path when they run in different worktrees.

## Start and use the room

Run the commands against the same target task store. In examples, `task_ledger.py` stands for `python3 -B fei-harness/tools/task_ledger.py`.

```sh
task_ledger.py room-create TASK-ID --actor cos
task_ledger.py room-register TASK-ID --actor cos --routing-id ROUTE-ID
task_ledger.py room-read TASK-ID --actor cos --after 0
```

In the stable CLI workflow, the room stays available on disk while individual sessions are idle. The COS resumes an assigned session for a handoff or question and passes the event ID and cursor. In Agent Teams, direct messages and the shared task list can provide live coordination when the client supports them. The durable record still lives in the ledger. [Claude Agent Teams](https://code.claude.com/docs/en/agent-teams)

The COS registers each real member from a current verified routing receipt. Include task ID, actual native member identity, CLI and store location, known members and roles, and first read position when starting a package. After registration and assignment, send these details and the dispatch brief to the same Claude session used to record the route. Read the room at startup, before consuming a cross-package input or making a handoff, after a wake-up, and before reporting final findings. Read incrementally with `--after` and the last seen sequence. Checkpoints replace repeated unchanged progress reports.

Record work-affecting messages in the room before sending a native notification. The rule covers peer exchanges, findings that affect a dependency, handoffs, actionable questions and answers, and COS decisions. Include the affected package or interface, evidence pointer, and decision needed if any. Use a key unique to the logical post and reuse it on retry. Use the available native message or a resumed Claude session to alert a recipient with the room sequence or event ID. Address the COS for authority requests and blockers requiring a decision.

```sh
task_ledger.py room-post TASK-ID --actor worker-one --kind observation \
  --topic first-manifest --text 'The initial manifest lacks the required work receipt. Attempt 1 is preserved. I can stage a new receipt after COS schedules retry.' \
  --key w1-first-manifest --recipient cos --ref evidence/collect-retry-cli.log

task_ledger.py room-post TASK-ID --actor cos --kind decision \
  --topic first-manifest --text 'Preserve attempt 1. Record independent FAIL on its missing receipt before opening a retry. W2 may finish the docs in parallel.' \
  --key cos-first-manifest --ref TASK-ID/W1
```

The chat shows a directed question as waiting on its recipient. The requested member answers with the question's event ID in `--reply-to`. Read the ID from the post result or `room-read`. After recording the answer, alert the recipient through the available native route or COS relay.

```sh
task_ledger.py room-post TASK-ID --actor worker-one --kind question \
  --topic export-columns --recipient worker-two --text 'Which export column contains the reference ID?' \
  --key w1-export-columns

task_ledger.py room-post TASK-ID --actor worker-two --kind answer \
  --topic export-columns --reply-to QUESTION-EVENT-ID --text 'The current manifest names reference_id.' \
  --key w2-export-columns --ref manifests/export.json
```

Keep secrets, private source content, and unnecessary personal data out of both channels. Reference evidence through paths the other member may already access. When native peer delivery is unavailable, the COS can alert the recipient through an available native route using the original room event ID. Record unavailable native delivery if acceptance depends on observing it.

If a member cannot post because registration or write access is missing, they can send an urgent factual report to the COS over native messaging. Before the team acts on the report, the COS records it under their own identity with the source, intended recipient, and access limitation. Restore authorized posting access when the member needs to send a linked answer or required brief acknowledgement. For a read-only explorer, record its output with the source session and evidence path as a COS relay. A relay cannot satisfy a required assignee acknowledgement. A relayed report preserves the source and the circumstances of delivery.

## Record outgoing COS prompts

Prepare the exact UTF-8 text in the task room before issuing a native launch, follow-up, question or verifier assignment. The recorder binds the text, byte length, hash, target and requested native tool to the task. Supply the stored prompt unchanged in the native call. Record the observed submission outcome after calling the client.

```sh
journal() { python3 -B fei-harness/tools/room_prompt.py "$@"; }
journal prepare TASK-ID --actor cos --key w1-brief --recipient worker-one \
  --tool 'claude --resume' --source /absolute/path/to/brief-message.txt
journal payload TASK-ID --actor cos --key w1-brief
journal payload TASK-ID --actor cos --key w1-brief --raw
journal outcome TASK-ID --actor cos --key w1-brief --state submitted \
  --result 'Observed Claude CLI exit 0 and saved the stream to the attempt log.'
```

Use `--tool 'claude --agent'` when starting a role or the actual `Agent` or `SendMessage` tool when available. Match the native target to the named room recipient and check the separate routing evidence. A recorded outcome describes submission. Verify delivery or model execution when the contract needs that evidence. Keep the prompt source, received stream and task record in the authorized project. Use the same key and next `--attempt` after a recorded failure when the target, tool and bytes are identical. Use a new key after changing the text.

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
task_ledger.py question TASK-ID W1 --actor worker-one --key csv-format-conflict --payload question.json
task_ledger.py resolve-question TASK-ID W1 --actor cos --question-id QUESTION-ID \
  --brief-id PRIOR-BRIEF-ID --payload answer.json
task_ledger.py brief TASK-ID W1
task_ledger.py ack-brief TASK-ID W1 --actor worker-one --brief-id CURRENT-BRIEF-ID \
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

Resolve blocking questions before affected collection or acceptance. When `status` shows an affected package under `stale_packages` with reason `brief`, retain old evidence paths and run `retry TASK-ID W1` for that package. Follow the resulting live dispatch and acknowledgement state. Bind new `collect` and `review` to the latest `--brief-id` and pass a current resumed-session observation with `--execution-evidence`. After current collection, prepare verifier routing with `dispatch-plan TASK-ID W1 --actor cos --kind verifier`. A revised plan includes the Brief ID and collection hash. Use distinct current work receipts and independent proofs tied to actual artifact versions. A renamed copy of earlier proof still has its earlier content.

## Recovery and limits

Recover with the same task ID, project, store, and actual recorded member identities. Run `room-read` as a registered member to recreate an older room's missing or stale `TEAM_CHAT.md` from its existing records. Read after the last known sequence and confirm order and state from `status`. Earlier posts stay visible. Directed wait and answer status comes from explicit event links and structured question records. Keep the original dispatch and review receipts. COS decisions and routing come from the task's actual commands and receipts. A prose message about a dispatch is coordination evidence.

Room membership and writer kinds are ledger checks over declared identities on the local filesystem. A process with write access or a caller supplying another member's identity can bypass that trust assumption. Claude session and model observations have their own [evidence gate](COS_MODEL.md). A room provides no confidentiality between registered members, no authentication service, no liveness guarantee, and no automatic change to native permissions.
