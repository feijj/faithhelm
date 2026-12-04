# Superpowers v7.0.2

This reference library contains a curated copy of the upstream `skills/` tree and its MIT `LICENSE`. The `SHA256SUMS` file inventories the bundled bytes. Files match the official release commit except for `skills/writing-skills/SKILL.md`, which links to [Anthropic's authoring guide](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices) in place of a bundled copy. On macOS run `shasum -a 256 -c SHA256SUMS` from this directory. On Linux run `sha256sum -c SHA256SUMS`.

| Source | Value |
| --- | --- |
| Official release | [obra/superpowers v7.0.2](https://github.com/obra/superpowers/releases/tag/v7.0.2) |
| Release published | 2026-11-03 at 22:17:54 UTC |
| Annotated tag object | [`c62ffea8267a70de07583e153544d355b6748a56`](https://api.github.com/repos/obra/superpowers/git/tags/c62ffea8267a70de07583e153544d355b6748a56), unsigned |
| Release commit | [`22f0b463e7a5e579904dd6211a520321035526f7`](https://github.com/obra/superpowers/commit/22f0b463e7a5e579904dd6211a520321035526f7) |
| Source archive | [GitHub commit tarball](https://codeload.github.com/obra/superpowers/tar.gz/22f0b463e7a5e579904dd6211a520321035526f7) |
| Downloaded source archive SHA-256 | `5f15e6bfa1b628ebabc84f88508b9652f5c7b8cb4529731e266006ba8f798976` |

Keep this library outside plugin and skill discovery directories. The FaithHelm COS selects a specific upstream method when it helps the current package and identifies the exact `skills/<name>/SKILL.md` to read.
