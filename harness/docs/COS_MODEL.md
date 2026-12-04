# COS model and roles

| Role | Model and effort | Responsibility |
| --- | --- | --- |
| COS | Task's Astra model | Interpret user intent, derive executable briefs, resolve worker questions, direct native dispatch, and accept and deliver results |
| `evidence_explorer` | Task's Sol model · `high` | Read-only investigation of originals and current call paths |
| `execution_worker` | Task's Sol model · `high` | One assigned work package, implementation, checks, and raw evidence |
| `independent_verifier` | Task's Sol model · `high` | Independent acceptance against the original goal and actual artifacts |

## Select the model pair

For a fresh `team_protocol: 2` task, the ledger reads `models_cache.json` under the active Codex home (`${CODEX_HOME:-$HOME/.codex}`). It picks the highest numeric release among the listed Astra and Sol slugs in each family. At creation it records both concrete slugs in the task's `model_selection`, visible in `status`. Omit package-level model values from new contract drafts. Use the recorded pair throughout the task and its retries. Existing tasks can recover their model choices from their recorded routes. Earlier receipts and audit records retain the concrete model names observed at the time.

Start a fresh root on the required Astra model. Select it in the client or pass the concrete slug to `codex --model`. Compare actual root metadata with the task's Astra selection before dispatch. If the catalog or matching native selection is unavailable, resolve the gap before proceeding with strict routing. See [installation and updates](../README.md).

## Dispatch and verify

Use `dispatch-plan` for the current package attempt. On the native collaboration surface, send the plan's concrete Sol `invocation.model`, `fork_turns: "none"`, `reasoning_effort`, and `agent_type`. A full-history spawn on that surface inherits the parent route. The default native type is `worker`. The plan can select a named Fei native role when the client supports it, such as `--native-role independent_verifier --kind verifier`. The role TOMLs define responsibilities and effort and leave model selection to the explicit native invocation. Include actual project instructions, authorized paths, original intent, and inputs in the cold-start brief. Check the live tool schema and confirm the surface exposes observable model metadata.

Record the native invocation, native identity and run reference, and observed root and child model selections. For supported JSONL evidence, use absolute `rollout.jsonl:line` locators. Point `native_source` to the parent spawn call linked to its native outcome. Point root selection to the parent spawn turn context and child selection to the child's first own turn context. Record desired configuration separately. Inspect selections promptly after the spawn. Missing observed selection is UNKNOWN. A selection that conflicts with the task's expected model is MISMATCH. The ledger requires VERIFIED routing for strict delegation, replacement, room membership, and independent review. Interrupt a misrouted worker before substantive work when possible. Preserve its evidence and dispatch a fresh correctly routed run or record the blocker. Continue unaffected authorized work.

Use [work package briefs](WORK_PACKAGE_BRIEFS.md) to carry task details and [the task room](TEAM_ROOM.md) to coordinate safely. The COS reads actual responses, collects files, and reviews the independent evidence before closing.

## Evidence limits

A valid route receipt represents what the cited client run metadata exposes. The local ledger matches recorded strings and artifact fingerprints. It has no authenticated connection to backend model identity or account-wide token usage. It also cannot authenticate a user or agent based on a declared CLI actor string. An accepted package is evidence for its own run and scope.
