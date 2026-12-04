# FaithHelm

**A chief of staff for verifiable AI teams.**

FaithHelm gives a lead AI agent the job of chief of staff (COS). The COS turns a request into bounded work, sends exact written briefs, and checks the evidence before delivery. You can see what each teammate was asked to do, which artifact was checked, and what the review still needs to establish. **Faith** echoes Fei. The **helm** is the COS role, steering the team on your behalf and within your authority.

## How FaithHelm started

Fei kept having to correct agents that announced completion too early. A more precise brief helped the assignee understand the work, but nobody could reliably reconstruct what had actually been sent, which instructions were current, or whether an independent reviewer had seen the same artifact. That experience led to a lifecycle with scope frozen before work, the exact outgoing prompt recorded before dispatch, readback of revised briefs, and proof against the actual candidate before delivery. In the shipped harness these live in the [task ledger](harness/tools/task_ledger.py), the [prompt recorder](harness/tools/room_prompt.py), and the [team-room protocol](harness/docs/TEAM_ROOM.md).

Lauren Tan’s software engineering talk *All Code Is Slop (Except Mine)* helped shape the ordering of those controls. Start with architecture that makes correct behavior easy and CI that catches repeatable errors. Verify observable running results through the real entry point, then use prose and skills for the judgment that a machine check cannot exercise. Build a reliable inner loop for one unit of work before scaling the outer loop that coordinates many agents. [Lauren Tan’s AI Engineer talk](https://ai.engineer/code/2026/talks/lauren-tan).

Tan’s pstack is a separate source of inspiration for agent playbooks that pair execution with repeatable verification and a reviewable trail. [pstack source](https://github.com/cursor/plugins/tree/main/pstack) · [pstack author metadata](https://github.com/cursor/plugins/blob/main/pstack/.cursor-plugin/plugin.json).

Fei’s adaptation extends that discipline to knowledge work. Keep current facts and dated decisions easy to find, and turn a recurring error into a regression check. For example, a report can cite checked paid-order records and still overstate what the records establish. To substantiate a count of customers, a reviewer must check whether the records identify distinct buyers and whether the period and coverage support the claim. The [registered research check](harness/docs/QUALIFIED_ACCEPTANCE.md) tests frozen claim IDs, citations and exact source values. Independent review tests whether the source supports the meaning of the claim. [Shared analysis on applying the approach to knowledge work](https://chatgpt.com/s/t_6b12a6745bdc819197384fe4c92a31a7).

## Choose an installation

Clone the release into a directory separate from the project where you want to use it. The portable installer and commands below use Python 3.9 or later.

```sh
git clone https://github.com/feijj/faithhelm.git
cd faithhelm
faithhelm_target=/absolute/path/to/your-project
```

| Client | Workflow and installation |
| --- | --- |
| Codex | Native ledger, model and agent routing receipts, exact prompt journal, independent review gate and qualified delivery. [Project-local setup](harness/README.md) · [Optional user-level setup](harness/README.md#optional-user-level-codex-install) |
| Claude Code | Use the [Claude-specific runtime](harness/ports/claude-code/README.md) for Claude orchestration or the portable workflow below. Choose one workflow for each task. |
| Grok Build | Portable workflow with project rules for both Agents Window and Terminal UI. [Grok Build setup](docs/CLIENT_SETUP.md#grok-build) |
| Google Antigravity | Portable workflow with a workspace rule. [Antigravity setup](docs/CLIENT_SETUP.md#google-antigravity) |

For the portable workflow, pick `grok-build`, `antigravity` or `claude-code`. Preview first and inspect the listed paths. Add `--apply` when ready. Each install is project-local and refuses conflicts with existing files. The resulting `.faithhelm/` contains its workflow, scripts, checks and demo fixtures, and can move with the project.

```sh
python3 -B scripts/install_portable.py --client grok-build --project-root "$faithhelm_target"
python3 -B scripts/install_portable.py --client grok-build --project-root "$faithhelm_target" --apply
```

Open a fresh agent session from the target project root. Run the [reconciliation example](examples/reconciliation/README.md) to see the actual checker accept a correct total and reject a total off by one cent. It also shows how to rehearse recording a prompt. For real work, use the [portable workflow](docs/PORTABLE_WORKFLOW.md) to capture the user's intent, assign a bounded package and obtain separate review. The portable CLI runs deterministic checks and records operator-observed send outcomes. The Codex workflow verifies native routing receipts against client execution records and uses the ledger to control acceptance and qualified delivery.

Codex, Grok Build, Antigravity and Claude Code can run the same [four portable checks](docs/PORTABLE_CHECKS.md) for bounded SQLite queries, exact decimal reconciliation, facts in embedded source records, and PDF page requirements. Claude Code’s dedicated runtime has its own ledger and exact prompt recording. Codex also has a machine-qualified release inventory profile.

## Paste into your coding agent

```text
Install FaithHelm for this project from https://github.com/feijj/faithhelm. Clone it into a separate directory, read its README and follow the setup for this client. Preview available installer changes. Keep the installation project-local and preserve existing project files and global settings. If a conflict blocks installation, report the exact path. After installation, run the documented positive and negative checks. For a real deliverable, act as chief of staff within the user's authorized scope, record the exact outgoing prompts, assign bounded work when actual teammates are available, and arrange independent verification of the delivered artifact. Report which checks actually ran, the evidence paths, and any independent review still pending.
```

## License

The original FaithHelm source is available under the [MIT License](LICENSE). Bundled third-party code has its own terms. [Third-party notices](THIRD_PARTY_NOTICES.md).
