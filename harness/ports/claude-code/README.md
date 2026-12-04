# FaithHelm for Claude Code

FaithHelm gives Claude Code a project-local workflow for work that needs a deliverable, coordinated investigation, or independent verification. Claude in the main session acts as the orchestrator (COS), workers own assigned files, and a separate verifier checks the result. A local ledger records the agreed scope, work packages, decisions, and acceptance.

## Install in a project

Use a macOS, Linux, or WSL terminal with Python 3.9 or later. Install Claude Code and sign in for live agent work. [Claude Code quickstart](https://code.claude.com/docs/en/quickstart)

From the FaithHelm checkout, run:

```sh
python3 -B harness/ports/claude-code/install.py --project "/path/to/your/project"
cd "/path/to/your/project"
claude --model opus
```

You can also build a standalone ZIP with `python3 -B harness/tools/package_claude.py`. Extract it, then run `python3 -B faithhelm-claude-code/install.py --project "/path/to/your/project"` from the extraction directory.

The installer adds FaithHelm rules, skills, and agents under `.claude/` and puts the ledger, guides, templates, evaluations, tests, and optional Superpowers library under `fei-harness/`. It preserves existing `CLAUDE.md`, Claude settings, and unrelated project files. A second run with the same files is safe. If a Fei path contains different content, a symlink, or an unexpected file type, the preflight stops before copying. Review the reported file before retrying, or use a separate project. [Project rules](https://code.claude.com/docs/en/memory), [Skills](https://code.claude.com/docs/en/skills), [Subagents](https://code.claude.com/docs/en/sub-agents)

## Use optional Superpowers methods

The release includes the upstream Superpowers v7.0.2 skills under `fei-harness/vendor/superpowers/skills/`. When the COS selects a method, record the package, reason, upstream version, exact file, and expected evidence in the room and bind the decision to the operative brief. [Selection and usage](fei-harness/docs/SUPERPOWERS_REVIEW.md)

Leave the library as a passive reference in the project. If Superpowers is already enabled as a separate plugin, review its activation before relying on FaithHelm's per-package selection rule. [Claude Code plugin management](https://code.claude.com/docs/en/plugins/install#manage-installed-plugins)

## Try a small task

Run these commands from the FaithHelm checkout to create a disposable project.

```sh
demo_project=$(mktemp -d)
python3 -B harness/ports/claude-code/install.py --project "$demo_project"
cd "$demo_project"
claude --model opus
```

Open `/agents` to find `fei-explorer`, `fei-worker`, and `fei-verifier`. Then enter the following prompt in Claude Code.

> Use FaithHelm to create a file named hello.txt containing one line, Hello from FaithHelm!, followed by a newline. Use a separate worker to create the file and a verifier to check its exact contents. Show me the task room path and the acceptance result.

You can also start with `/fei-intent-router` and describe your own task. The COS checks the exact available models and live agent evidence. See the [model and roles guide](fei-harness/docs/COS_MODEL.md) for supported launch and evidence paths.

## Follow a task

Keep the task room open in an editor at `fei-harness/.state/tasks/<TASK-ID>/TEAM_CHAT.md`. It shows questions, replies, decisions, and outstanding responses. Reopen the file to check for updates. Keep `fei-harness/.state/` out of shared files and commits. The room guide covers the [ledger and exact outgoing prompt records](fei-harness/docs/TEAM_ROOM.md#record-outgoing-cos-prompts).

Claude Code controls which tools, models, and team features the current session can use. Experimental agent teams require an interactive session with explicit opt-in. The ledger records declared room identities and writes a local Markdown view. [Operating model](fei-harness/docs/OPERATING_MODEL.md), [Claude Code agent teams](https://code.claude.com/docs/en/agent-teams)

## Run the local checks

Run the standard-library tests from an installed project or the extracted release directory.

```sh
python3 -B -m unittest discover -s fei-harness/tests -v
```

These tests use temporary projects and synthetic artifacts. Live Claude routing and agent behavior are covered separately by the procedures in the [acceptance guide](fei-harness/docs/ACCEPTANCE.md) and [behavior evaluations](fei-harness/evals/BEHAVIOR_CASES.md).

The native Claude adapter uses its own project ledger and routing evidence. The Codex runtime provides all five qualified machine profiles. The portable runtime exposes the four shared SQLite, reconciliation, research, and PDF validators.
