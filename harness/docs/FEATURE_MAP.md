# Fei Harness feature map

| User entry | Owner | Drive and expected result | Evidence |
| --- | --- | --- | --- |
| Install into another project | `tools/install_project.py`, `overlay/` | Preview, install, preview again. Missing files are created, matching files stay unchanged, and conflicts preserve the existing target. | Installer tests and structure check |
| Route a worker or verifier | `tools/task_ledger.py` | Render `dispatch-plan`, run real native spawn, gather actual metadata, then record `routing-receipt`. Strict acceptance rejects missing or mismatched observed selections. | Runtime regression and native evidence |
| Send and read team updates | `tools/task_ledger.py` | Create room, register verified route, post and read from another member after a cursor. Attempt an unauthorized decision and require rejection. | Room regression and native evidence |
| Run or recover a task | `tools/task_ledger.py` | Create, start, delegate, then query from a fresh process. The same task ID and current state remain visible. | CLI smoke |
| Independently verify | `tools/task_ledger.py` | Collect, begin review, record proof, complete. Acknowledgement, missing artifacts, reused evidence, or absent approval cannot close the task. | Unit tests and smoke |
| Retry or reopen | `tools/task_ledger.py` | Review FAIL then `retry`, or evidence drift then reopen. Recheck in a fresh process and read the audit record. | CLI smoke and cross-package regression |
| Discover project instructions and skills | `AGENTS.md`, `.agents/skills`, `.codex/agents` | Inspect current prompt input and skill catalog. Test actual activation in a fresh chat. | [Native discovery](CODEX_NATIVE_MAPPING.md) |
| Build a project verification path | `fei-verification`, [Feature Map template](../templates/FEATURE_MAP.md) | Launch, Doctor, Drive, Evidence, and Cleanup on the real project entry point. Preserve original output. | Target project receipt |
| Improve a workflow | `fei-reflect-correct`, `fei-evals` | Reproduce a historical failure, run the regression, record behavior and approval. | [Behavior cases](../evals/BEHAVIOR_CASES.md) |
