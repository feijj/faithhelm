# FaithHelm for Codex

Start with the requested outcome. Handle routine work directly and verify it. Use a team for an existing ledger task, an explicit audited run, a project mandate, a qualifying L1 task or consequential engineering requiring independent sign-off. [Changes and deployment scope](https://github.com/feijj/faithhelm/blob/main/docs/CODEX_WORKFLOW.md) · [Returning corrections to the original owner](docs/OPERATING_MODEL.md#corrections-and-continuity)

For full runs, FaithHelm uses a chief of staff (COS) to turn the user's goal into scoped assignments and a separate verifier to check delivered work. The local ledger records the current brief, native routing evidence, artifact versions and acceptance.

## Install in a project

Use Python 3.11 or newer on macOS, Linux or WSL. From a FaithHelm checkout, point the installer at an existing project directory. The first command previews the exact files. Use the second to apply the plan.

```sh
python3 -B harness/tools/install_project.py --project-root /path/to/project --with-runtime
python3 -B harness/tools/install_project.py --project-root /path/to/project --with-runtime --apply
```

The installer adds the runtime under `harness/`, agent roles under `.codex/agents/`, skills under `.agents/skills/` and project instructions in `AGENTS.md`. Existing project instructions are preserved. If the installer prints `MERGE_AGENTS`, copy the FaithHelm section from `harness/overlay/AGENTS.md` into the existing project instructions. Conflicting files stop installation before copying. Repeating an install with matching files is safe.

For a checkout that already contains the runtime and overlay, run `python3 -B harness/tools/install_project.py --apply` from the project root. Advanced users updating an installed overlay can preview a reviewed sync with `--plan-sync`, then pass the saved plan to `--sync-manifest`. Use `--apply` with the reviewed manifest to perform the edits and save backups.

Start a fresh Codex session in the target project. Choose the actual Astra model available in its native catalog. Strict native routing also needs a listed Sol model, a collaboration surface exposing native dispatch, and access to the execution records used by the route verifier. [Native model and role protocol](docs/COS_MODEL.md)

## Optional user-level Codex install

Choose project-local setup for project-specific use. If you want FaithHelm available across projects, review the managed user install. Python 3.11 and a Codex home with an existing native model catalog are required.

```sh
python3 -B harness/tools/install_global.py
python3 -B harness/tools/install_global.py --apply
python3 -B harness/tools/install_global.py --rollback RECEIPT-ID
```

The first command previews changes. With `--apply`, the installer writes the ledger, passive reference library, docs and verification tools under `$CODEX_HOME/fei-harness/`, installs user skills and roles, adds a managed section to effective Codex instructions and sets the top-level Codex model to the selected Astra model. Rollback restores the exact latest managed receipt if files still match. Use `--home` and `--codex-home` to select explicit targets. Use `--instructions-only` for the managed instruction block and optional-method policy only.

The launcher uses the target project's ledger store. This example assumes the default Codex home or an existing `CODEX_HOME` value.

```sh
faithhelm_runtime="${CODEX_HOME:-$HOME/.codex}/fei-harness"
python3 -B "$faithhelm_runtime/tools/task_ledger.py" --project-root /path/to/project qualified-profiles
```

## Use the ledger for full runs

Identify the actual project root and use its instructions. Choose a [qualified acceptance profile](docs/QUALIFIED_ACCEPTANCE.md) for covered requests or copy the [standard contract](templates/TASK_CONTRACT.json) and replace its sample inputs and acceptance criteria.

```sh
python3 -B harness/tools/task_ledger.py qualified-profiles
python3 -B harness/tools/task_ledger.py create --spec /path/to/task-contract.json
python3 -B harness/tools/task_ledger.py start TASK-ID
python3 -B harness/tools/task_ledger.py room-create TASK-ID --actor /root
python3 -B harness/tools/task_ledger.py brief TASK-ID W1
python3 -B harness/tools/task_ledger.py dispatch-plan TASK-ID W1 --actor /root
```

Use the [work package brief](docs/WORK_PACKAGE_BRIEFS.md) and [team room](docs/TEAM_ROOM.md) instructions to record the exact outgoing prompt, submit the native call, and verify and record the returned route. Register the worker, confirm its assignment, collect the artifacts, and route a separate verifier through the entry points in the [operating model](docs/OPERATING_MODEL.md). The room's Markdown view opens at `harness/.state/tasks/TASK-ID/TEAM_CHAT.md`. Keep the store, original outputs, and native execution evidence local.

Use `status` and `audit` to recover work and identify stale evidence. Run the same runtime, project root and store throughout a task. Use `--help` on the ledger and its subcommands to see their arguments.

## Run local checks

From the distribution checkout, run the source tests and local CLI smoke. They exercise synthetic projects and isolated evidence stores. Poppler is needed for the PDF-rendering cases.

```sh
python3 -B harness/tools/validate_harness.py
python3 -B -m unittest discover -s harness/tests -v
python3 -B harness/tools/smoke_test.py
```

See the [behavior cases](evals/BEHAVIOR_CASES.md) for verifying actual native sessions and the [optional methods](docs/SUPERPOWERS_REVIEW.md) guide for using the bundled Superpowers files.

In an installed project, `python3 -B harness/tools/probe_codex.py --expect-passive-superpowers` uses the installed Codex CLI to check project instructions and skill discovery without asking a model to run a task.
