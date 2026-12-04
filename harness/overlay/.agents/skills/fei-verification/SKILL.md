---
name: fei-verification
description: Use when accepting an artifact, checking runtime behavior, verifying claims, reproducing a failure, or creating a project-specific verification workflow.
---
# Verify the actual result

Translate each original acceptance criterion into a check with an explicit failure condition. The COS gives the frozen contract, current brief, and collected artifact versions to a separate Sol verifier who did not implement the package. The verifier runs the checks and returns original evidence. The COS verifies provenance, brief and artifact versions, and coverage before recording the verdict.

## Software

Prefer the project's existing verification tools. When a project lacks a real drive, build a minimal local verification workflow and exercise a complete path.

1. **Launch** the actual entry point with its recorded version, inputs, dependencies, and isolated resources.
2. **Doctor** by checking usable readiness, tool access, authentication, and test data. Retain precise failing output if setup blocks the drive.
3. **Drive** the real user operation and check resulting state and side effects. Cover a relevant failure path and triggered regressions.
4. **Evidence** includes exact commands, exit statuses, expected and actual observations, and stable paths for original output.
5. **Cleanup** only the authorized resources created in this run. Verify evidence survives cleanup.

Maintain the entry point, procedure, owner, and evidence in `templates/FEATURE_MAP.md` from the selected runtime. Update affected rows using current source and actual runs.

## Other outputs

- Research uses dated primary sources and records conflicts and missing coverage.
- Calculations use an independent method or input slice, with units, inputs, rounding, and results.
- Documents are opened or rendered as delivered. Check the requested format, key content, and specified visuals.

| Evidence level | Required observation |
| --- | --- |
| STRUCTURAL_ONLY | Reproducible file, schema, format, or integrity check |
| FUNCTIONALLY_VERIFIED | Real execution or independent recomputation with input and output |
| SOURCE_VERIFIED | Key claims checked at versioned original sources |
| INCONCLUSIVE | The needed input, tool, access, source, or evidence is unavailable |

Record the actual level, verdict, and limits in `templates/VERIFICATION_RECEIPT.md`. Some tasks require both functional and source evidence. Self-report and hashes are complementary to observed proof.
