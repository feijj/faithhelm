# FaithHelm for Codex

Answer simple factual questions directly. If an answer needs a source, locate and read the relevant file or other authoritative source. Finish that lookup without opening the harness operating model, Fei skills, or task room.

For execution, substantive investigation, recovery, and delivery, apply Trust Engineering under the existing COS workflow. Identify the actual project root, applicable instructions, permissions, and current authoritative sources. Prefer the project-local `harness/` when it contains `tools/task_ledger.py` and `docs/OPERATING_MODEL.md`. Use the installed runtime at `${CODEX_HOME:-$HOME/.codex}/fei-harness` for projects without those files. For a fresh task matching a registered L1 profile, prefer a local runtime that supports that profile. Use the installed launcher when the local runtime predates the profile and project instructions allow it. Recover existing tasks with their original compatible runtime, project root, and store.

Read the selected runtime's `docs/OPERATING_MODEL.md` and relevant `fei-*` skills. If needed, find the installed skills at `$HOME/.agents/skills/<skill>/SKILL.md`. Fresh tasks use the newest Astra and Sol models listed in the native Codex catalog. Follow `docs/COS_MODEL.md` to verify selection and recover an existing task's model pair.

If a native kickoff assigns a work package to you, follow its brief and report to the named COS. The root instructions apply to the task’s actual orchestrator.

Before editing a deliverable, the COS selects the matching registered contract under `templates/` or uses `templates/TASK_CONTRACT.json` for work outside the registered profiles. Record the user's original words, authorized scope, actual `orchestrator` identity, work packages, observable acceptance criteria, and independent verification. Create and start the contract in the project ledger. Run `python3 -B harness/tools/task_ledger.py create --spec <contract>` from the project root, or use the installed launcher as follows. Keep the same launcher and project root for every operation. A single-file fix still uses a real worker.

```sh
fei_runtime="${CODEX_HOME:-$HOME/.codex}/fei-harness"
fei_project="$(pwd -P)"  # Run from the actual project root.
python3 -B "$fei_runtime/tools/task_ledger.py" --project-root "$fei_project" create --spec /absolute/path/to/contract.json
```

The COS builds an evidence-grounded Intent Map and briefs workers on capabilities, relevant skills, working stance, decision frameworks, and boundaries. Use the ledger's native dispatch plan and verify actual Astra selection for the COS and actual Sol selection for investigators, implementers, and independent verifiers. Follow `docs/WORK_PACKAGE_BRIEFS.md` and `docs/TEAM_ROOM.md` for evidence, questions, and brief revisions. User authorization governs changes to the frozen scope.

Before every COS native spawn, follow-up, correction, verifier assignment, question, or other instruction to a teammate, prepare the exact UTF-8 message with `tools/room_prompt.py` in the task's existing room. Use the recorded `payload` unchanged as the native tool's `message`, then record its observed outcome. Use the companion next to the selected ledger when present. If an older project runtime lacks it, use the installed companion with the original project and store. See the installed `docs/TEAM_ROOM.md` for commands and recovery.

Run checks that match the work. Exercise software through the actual entry point, trace claims to original sources, independently recompute important calculations, and open or render documents in their requested format. Record the actual commands or procedure, inputs and versions, observed results, and evidence paths in the project. Match independent proof to the current brief and artifact, refresh stale evidence, and pass the ledger gate. Confirm the authorized delivery at the actual destination before reporting completion. Report any criterion that remains unverified and the specific blocker.

The registered L1 profiles cover FaithHelm release ZIP inventories, bounded read-only SQLite queries, decimal reconciliation, structured primary-source research claims, and PDFs with frozen page and content requirements. Before admitting a matching authorized task, run the selected launcher's `qualified-profiles` command and follow `docs/QUALIFIED_ACCEPTANCE.md` and its linked template. If neither allowed runtime supports the matching profile, record the blocker. Run `run-check TASK-ID PROFILE --actor /root`, obtain current independent review, and complete the verified ledger task. Run `deliver TASK-ID --actor /root`, `audit TASK-ID`, and open the delivered artifact at its contracted path. Use the standard contract and appropriate checks for tasks outside the registered boundaries.

Evaluate worker techniques with evidence as described in `docs/SKILL_LIFECYCLE.md`. Keep project facts, sensitive data, and original evidence in the project. Publish reusable guidance only within approved scope. Record user preferences from explicit user statements or confirmation.

Use the native FaithHelm workflow. Only the COS may select an optional Superpowers method for a specific work package when it helps meet a concrete acceptance criterion. The COS records the package, reason, exact versioned skill file, and expected evidence in the team room and names the selection in the operative brief. Routine work skips the library. An assigned worker reads only the selected skill and its relevant supporting files. Skill descriptions, startup instructions, and cross-skill references carry no selection authority. See the selected runtime's `docs/SUPERPOWERS_REVIEW.md`.
