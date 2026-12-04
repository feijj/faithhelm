# Acceptance and coverage

| Level | Basis |
| --- | --- |
| `STRUCTURAL_ONLY` | File layout, schema, parseability, fingerprints, or independent static inspection |
| `FUNCTIONALLY_VERIFIED` | A real action, runtime result, or independent computation with reproducible input and output |
| `SOURCE_VERIFIED` | Material claims checked in accessible, versioned originals |
| `INCONCLUSIVE` | A needed source, capability, authorization, observation or artifact is unavailable |

Use PASS, FAIL, INCONCLUSIVE or NOT_RUN for each frozen criterion. Record the actual environment, inputs, operative Brief ID, artifact versions, outputs, failure paths and evidence provenance in the [verification receipt](../templates/VERIFICATION_RECEIPT.md). Some deliverables require more than one kind of verification.

1. **Structure and installation.** Extract the delivered archive into an empty directory. Install into a blank project and one with existing Claude configuration and instructions. Check paths, frontmatter, rerun behavior, conflict handling and preserved unrelated files.
2. **Local mechanics.** Use isolated fixture inputs for create, dispatch, collect, review, retry, acknowledgement, drift and recovery. Exercise wrong route, reused proof, blocked question, stale brief, stale artifact and direct-answer controls as applicable. Label simulated session events as fixtures.
3. **Claude discovery.** Observe registered roles, loaded project rule, discoverable skills and actual invocation. Report discovery mechanisms separately when client, permissions or authentication limit one check.
4. **Native execution.** Route separate actual COS, worker and verifier sessions. Record real model selections, observed turns, room entries, current brief acknowledgements, real outputs, independent review and gate state. Test Agent Teams delivery only when that feature is part of the acceptance.
5. **Comparative behavior.** Compare anonymous outputs and run evidence in matched baseline and candidate conditions. Use the [behavior cases and rubric](../evals/BEHAVIOR_CASES.md) and record sample size and coverage.

A passing local gate records consistency of the submitted versions and evidence files. The COS still opens the actual artifacts and receipts, checks scope and provenance, and reports observed coverage in the verification receipt.
