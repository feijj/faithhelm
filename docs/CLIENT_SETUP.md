# Set up a portable client

Use an existing project directory on macOS or Linux with Python 3.9 or later. The installer previews by default and checks all destination files before installation. An exact existing file is reusable. A different file, symlink or occupied directory at a required file path stops installation before writes. Unexpected filesystem errors can leave earlier files installed. After resolving the filesystem error, repeat the same command to finish. The installer makes no network calls and writes no user-level configuration.

Run the commands from the FaithHelm checkout. Replace `/absolute/path/to/your-project` with the directory you will open in your client. Omit `--apply` for a preview. You can install more than one client rule in the same project. Manage each task under one selected workflow throughout its life.

## Grok Build

```sh
python3 -B scripts/install_portable.py --client grok-build --project-root /absolute/path/to/your-project --apply
```

The installer writes `.cursor/rules/faithhelm.mdc` with `alwaysApply: true` for the Agents Window and `.grok/rules/faithhelm.md` for the Terminal UI. Open a fresh session from the project root. The Terminal UI requires folder trust for project rules and honors Git ignore rules. In the Terminal UI run `grok inspect` from the project to confirm the rule was found. [Agents Window rules](https://docs.grok.com/build/agents-window/rules) · [official Terminal UI project rules guide](https://github.com/xai-org/grok-build/blob/main/crates/codegen/xai-grok-pager/docs/user-guide/12-project-rules.md).

## Google Antigravity

```sh
python3 -B scripts/install_portable.py --client antigravity --project-root /absolute/path/to/your-project --apply
```

The installer writes `.agents/rules/faithhelm.md` with `trigger: always_on`. Start the project workspace in the app or launch the CLI from the project root. [Antigravity rules](https://antigravity.google/docs/rules) · [workspace customization discovery](https://antigravity.google/docs/customization-discovery?tab=cli).

## Claude Code

```sh
python3 -B scripts/install_portable.py --client claude-code --project-root /absolute/path/to/your-project --apply
```

The portable installer writes `.claude/rules/faithhelm.md` as a project-wide rule. Start a new Claude Code session from this project with project settings enabled. Use the [Claude-specific FaithHelm runtime](../harness/ports/claude-code/README.md) when you want its role files and lifecycle. [Claude Code project rules](https://code.claude.com/docs/en/memory#organize-rules-with-clauderules).

## Confirm the handoff

Ask the agent to open `.faithhelm/WORKFLOW.md` and run the positive and negative controls in `.faithhelm/examples/reconciliation/README.md`. This is also the manual entry point when your client does not discover the installed rule. Both controls exercise the same local checker that the agent will use for a compatible real task.
