# Optional Superpowers methods

Start from the native Fei workflow and the work package's normal evidence requirements. Routine work skips the Superpowers catalog. Only the COS may select an upstream skill for a specific work package. A selection is appropriate when an identifiable problem makes the technique useful for an acceptance criterion the package already has.

Record the decision in the team room and reference it in the operative brief. Identify the work package and assignee, the problem and reason for the selection, the exact versioned `SKILL.md` path, and the evidence the technique should produce. A worker may suggest a technique to the COS with these details. The operative brief is the worker's authority to open the selected skill directly and use relevant supporting files within that skill. A follow-on skill needs its own COS decision and brief. Fei owns scope, permissions, routing, approval, and independent acceptance throughout.

## Example

An intermittent failure in a named package's existing import test may benefit from `systematic-debugging`. After observing differing results from the same fixture, the COS can record a decision like the example below. Replace the absolute path with the installed file and use the recorded version of that copy.

```sh
python3 -B harness/tools/task_ledger.py room-post TASK-ID --actor /root --kind decision \
  --recipient /root/import-worker --topic optional-method --key w1-import-debugging \
  --text 'W1 may consult systematic-debugging from Superpowers v7.0.2. Identical fixture runs alternate between pass and fail. Use source tracing to isolate the first divergent state. Return the reproduction, observed state at the responsible boundary, and the clean rerun.' \
  --ref /absolute/path/harness/vendor/superpowers/skills/systematic-debugging/SKILL.md
```

When the package already has its brief, incorporate the decision through the [brief revision workflow](TEAM_ROOM.md#version-and-acknowledge-the-instructions). A routine lookup of the import command uses the relevant source directly.

## Passive library and verification

The optional library belongs at `<project>/harness/vendor/superpowers` or `${CODEX_HOME:-$HOME/.codex}/fei-harness/vendor/superpowers`. The snapshot has upstream provenance and file hashes next to `skills/`. Keep the library out of skill discovery directories, their symlinks, enabled plugins, startup hooks, and commands. Keep the upstream bootstrap and orchestration helpers passive. For verification, recover the COS's room decision and current brief, check the selected file against the recorded upstream version, and inspect the evidence named in that brief.
