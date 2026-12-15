# Client setup and migration

Use the text in [the short rule](../integrations/portable-rule.md) at the scope you want. For Codex, merge it into the appropriate AGENTS.md. For Claude Code use CLAUDE.md or the project rules directory. For Orca add it once to a relevant bot's instructions if it is not already inherited. Keep client-specific permission, privacy and language requirements in force. Start a fresh session after changing instructions.

## Upgrading from a previous release

Back up your instructions. Replace only the old managed Fei COS or Fei Superpowers selection sections, preserving unrelated content. For a project overlay inspect the section headed “Fei Codex Harness” and keep any project additions. Archive the old Fei skills and any matching installed agent profiles outside client discovery. Retire any old Claude project rule named fei-harness.md. Preserve historical evidence, unfinished work and local data. Inspect existing installs before replacing any files. The new release does not ship a team runtime, model policy, agent profiles, startup hooks or a prompt journal.

## Optional project checks

Preview the files first. Use an existing project outside this repository. The checks-only option leaves all client instructions alone.

```sh
python3 -B scripts/install_portable.py --client checks --project-root /path/to/project
python3 -B scripts/install_portable.py --client checks --project-root /path/to/project --apply
```

For a new project, choosing `claude-code`, `grok-build` or `antigravity` instead also installs the short rule. The installer refuses conflicting files. Keep old evidence separately and compare changes before upgrading. From the target project, [try the reconciliation example](../examples/reconciliation/README.md). The tools are optional for every client.
