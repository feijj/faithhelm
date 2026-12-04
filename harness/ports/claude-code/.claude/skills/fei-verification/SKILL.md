---
name: fei-verification
description: Independently verify runtime behavior, facts, calculations, or artifacts. Use to reproduce failures, accept a deliverable, and establish a project's verification workflow.
---

# Verify the actual result

Translate each frozen criterion into an action with an explicit failure condition. The COS supplies the contract, operative Brief ID, current manifest, and acceptance criteria to a distinct `fei-verifier` session. The verifier checks the actual result and saves original proof. The COS checks provenance, independence, versions and coverage and reruns decisive findings before recording acceptance.

## Software and interfaces

Prefer a working project verification driver. When it is missing, build a minimally invasive procedure and exercise one complete journey.

1. **Launch.** Start the actual entry point with recorded versions, dependencies, and owned local resources.
2. **Doctor.** Check usable readiness, authorization, tool access, input origin and expected environment. Preserve precise errors when the drive is blocked.
3. **Drive.** Reproduce the original failure where applicable. Exercise the normal user action, resulting state, important side effects and relevant negative or regression paths. A green narrower test can support its own criterion.
4. **Evidence.** Save exact commands or user actions, inputs, outputs, exits, captures, versions and a short expected-versus-observed verdict. Bind collected artifacts to versions and receipt provenance.
5. **Cleanup.** Remove only authorized resources created for the check. Verify that original evidence survives.

Record owner, entry, procedure, and evidence in the project's [feature map](../../../fei-harness/templates/FEATURE_MAP.md). Confirm the new or changed row on the real surface before relying on it.

## Other deliverables

- Open or render the actual document. Check format, required content and visuals, and consistency across affected sections.
- Trace research claims to dated original sources. Preserve material conflicts, authority, and missing coverage.
- Recompute calculations independently using the applicable inputs, units, rounding and assumptions. Compare the delivered headline and details with the verified values.

Use `STRUCTURAL_ONLY` for file or schema checks, `FUNCTIONALLY_VERIFIED` for actual execution or independent computation, `SOURCE_VERIFIED` for original source checks, and `INCONCLUSIVE` when evidence cannot settle the result. Record PASS, FAIL, INCONCLUSIVE, or NOT_RUN by criterion in the [verification receipt](../../../fei-harness/templates/VERIFICATION_RECEIPT.md). Some outcomes require both source and functional verification. Preserve former proof when an artifact or brief changes and obtain current evidence.
