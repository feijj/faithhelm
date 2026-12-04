# Verification Receipt

- Task ID, package ID, Scope ID, attempt, current Brief ID, and collection reference
- Actual verifier identity, native run reference, and independence basis
- Reviewed artifact paths, version, and SHA-256
- Time, environment, input versions, and coverage limits

| Frozen criterion | Exact command, user action, or primary source | Expected | Observed | Original evidence | Level | Result |
| --- | --- | --- | --- | --- | --- | --- |
| Observable acceptance criterion | Command and arguments, steps, or source locator and revision | Explicit assertion | Exit, response, measurement, or observed finding | Actual log, capture, dataset, or tool receipt | STRUCTURAL_ONLY / FUNCTIONALLY_VERIFIED / SOURCE_VERIFIED / INCONCLUSIVE | PASS / FAIL / INCONCLUSIVE / NOT_RUN |

- Negative and regression checks
- Gaps, failures, missing evidence, and concrete recovery
- Conclusion and applicable approval reference

Record PASS when the check ran and the evidence is accessible. Preserve the original receipt when an artifact or proof changes, and verify the new version.
