# Codex workflow changes

This update changes how the native Codex integration chooses a workflow and returns work for correction. It covers both the [user instructions](../harness/GLOBAL_AGENTS.md) and [project template](../harness/overlay/AGENTS.md). It leaves the ledger state machine, permission checks, Claude Code port and portable clients unchanged.

## What changes in everyday work

| Previously | Current behavior | Example |
| --- | --- | --- |
| A deliverable or a one-file edit could start a full team. | Start with one owner and check the actual result. | Fix a typo and inspect the diff. For a local bug, reproduce it and run the affected test. |
| Generic tasks could activate several Fei skills. | Choose by the capability needed. Read the detailed protocol only for the applicable work. | Summarizing a document needs a fidelity check. Asking how a PDF works does not trigger qualified PDF delivery. |
| A blocked method could interrupt the whole task. | Use another permitted method and continue independent work. Ask for a consequential decision or missing authority. | If two deletion targets are plausible, identify them read-only and wait for the choice before deleting. |
| A fresh assignment could lose the context behind a rejected version. | Prefer the original reachable owner. Keep acceptance independent. | Return the failing check and current artifact to the implementer. Recheck the corrected version and affected dependencies. |

The six skills now separate contract design, team operation, history recovery, acceptance testing, evaluation and recurring process correction. Routine checks still belong to the person or agent completing the work.

## When to use a full team

Continue an existing ledger task under its original runtime, project and store. For new work, use the full workflow when the user requests an audited team, the project mandates it, the inputs and acceptance conditions match a [qualified L1 profile](../harness/docs/QUALIFIED_ACCEPTANCE.md), or a high-impact engineering change requires independent sign-off. A file extension or the number of steps alone is insufficient.

Full runs retain scope control, model and identity checks, the exact prompt journal, independent review of the collected version and applicable delivery gates. See the [operating model](../harness/docs/OPERATING_MODEL.md). Never report a team review or a completed external action based on an acknowledgement alone.

## Returning work to its owner

| Situation | Action |
| --- | --- |
| In-scope correction before collection | Follow up in the verified thread with the current version, failure evidence and requested change. Record the message under the team protocol. Preserve any required brief revision and acknowledgement. |
| Independent review failed | Preserve the rejected artifact and review. Run the ledger retry procedure. Recover the last assignee for this package from delegation or handoff history if the active fields were cleared. Verify reachability, identity, authority and the current attempt's route before delegation. An old route ID is stale. |
| Owner is unavailable or unsuitable | Record the reason, prevent concurrent edits and give one successor the latest brief, decisions, version, failure and outstanding work. Use ledger handoff only for assigned, uncollected work. After retry use the current dispatch plan. |

This policy guides the orchestrator. The ledger does not automatically reconnect a thread. A matching display name or room entry cannot establish that an agent is reachable. Thread availability after restart depends on the client. Preserve enough state in the project for another owner to resume without repeating external actions.

## Where the rules apply

Publishing this repository changes the source available to installers. Each running host still needs the appropriate instructions and runtime.

| Entry point | Scope and verification |
| --- | --- |
| Codex user install | Applies to sessions that read that Codex home. Check `CODEX_HOME` (default `~/.codex`), any `AGENTS.override.md`, and project instructions. |
| Codex project install | The checked-out project provides its own instructions, roles, skills and runtime. An older local rule can still mandate a full team. |
| Orca on the same machine | Verify the Codex home selected for that account. A managed account can have a separate home. Check the actual instructions and skill paths. |
| SSH, remote Orca server, cloud VM or Codex cloud workspace | Check the host where the agent runs. Deploy the project files or provision the runtime there. For disposable environments, repeat provisioning on creation and retain approved task state separately. Never copy credentials or personal session history into the repository. |
| Other clients | Use their own integration. A Codex installation does not configure other applications or account memory. |

See [Codex instruction discovery](https://learn.chatgpt.com/docs/agent-configuration/agents-md), [Codex in Orca](https://orca.dev/docs/agents/codex) and [Orca execution locations](https://orca.dev/docs/ways-to-run).

## Upgrade and check

Use a fresh checkout and the [installation instructions](../harness/README.md). Preview before applying. For a managed user install, review the full installer plan including its model selection. The instructions-only option leaves the old skills and operating model in place. Resolve legacy skill-directory conflicts before applying a full upgrade.

For a project install, check for a previous managed section or custom instructions. Preserve local additions. A reviewed overlay sync uses the **target project's** existing runtime as its source. Refresh that runtime and its overlay from the reviewed release first, or compare a clean installation in an empty directory with the project and merge the required files. Preserve the project's ledger and evidence. Keep backups for rollback.

Start a fresh session on the intended host. Check the effective instructions, then try a routine edit and an audited task in a disposable project. The ordinary edit should finish with a relevant check and no new ledger. The audited case should preserve independent acceptance. If model or identity evidence is unavailable, report that limitation.

Run these checks from the distribution root with Python 3.11+ and Poppler installed.

```sh
python3 -B harness/tools/validate_harness.py
python3 -B -m unittest discover -s harness/tests
python3 -B harness/tools/smoke_test.py
```

The regression suite checks instruction agreement and the ability to bind an original worker to a fresh attempt while rejecting stale routing. The [behavior cases](../harness/evals/BEHAVIOR_CASES.md) cover live follow-up and fallback. Ledger fixtures alone cannot demonstrate that a particular client will resume an agent.
