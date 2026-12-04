# Opt in to Superpowers with Fei

The library is pinned to Superpowers v7.0.2 and lives under `fei-harness/vendor/superpowers/` after installation. Its `UPSTREAM.md` and `SHA256SUMS` identify the source commit and bundled files. Keep the library passive in that directory so Claude can read selected upstream files without loading Superpowers at startup. [Superpowers release](https://github.com/obra/superpowers/releases/tag/v7.0.2)

## Select a method for a work package

1. The COS decides whether a specific method would help meet a concrete acceptance criterion. Examples include reproducing a failure with competing explanations, testing a regression through the normal entry point, and examining an uncertain design tradeoff. Ordinary lookups and routine work skip the upstream library.
2. The COS records the package and assignee, reason, upstream version, exact `SKILL.md` path, and expected evidence as a room decision. Bind the decision to the operative brief and include the file, intended method, and expected evidence there. If an assigned package needs a new instruction, revise the brief. [Brief revision workflow](TEAM_ROOM.md#version-and-acknowledge-the-instructions)
3. The assignee reads the selected file and follows its relevant technical guidance under the user's authorization and the Fei brief. Read any supporting reference needed by the selected method. Route a proposed follow-on skill back to the COS. Fei retains responsibility for approvals, dispatch, scope, and independent acceptance.

For example, the COS can ask the W1 assignee to use Superpowers v7.0.2 at `fei-harness/vendor/superpowers/skills/systematic-debugging/SKILL.md` after the same parser fixture produces conflicting results. The expected evidence is the reproduction, the first point where the observed state diverges, and a clean rerun. An unselected package proceeds under its ordinary Fei brief.

If an upstream file refers to a native invocation or a plugin-only path, use the passive file and its included references where applicable. The `using-superpowers` bootstrap stays dormant. Record the selected file and the actual check or output in the work receipt before counting the method as applied.
