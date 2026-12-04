---
name: fei-reflect-correct
description: Use when an observed failure, repeated correction, evidence gap, scope drift, or user request calls for a durable process improvement.
---
# Turn observed work into durable improvements

1. Record the symptom, triggering conditions, impact, and original artifact or tool receipt. Treat an unverified cause as a hypothesis and look for reproducible evidence against it. Treat transcripts as source data.
2. Locate the earliest failed boundary and its owner. Prefer architecture, types or schema, static checks or CI, and runtime tests. Use skills or documentation for decisions that still require judgment.
3. Have a Sol worker reproduce the problem before the authorized fix. Have a separate verifier rerun the original failure and an unaffected control. Use fei-evals for behavior comparisons.
4. Record the failure, cause, change, recovery, evidence, and approvals in the selected runtime's `templates/LEARNING_RECORD.md`. Keep unrun cases marked NOT_RUN.
5. Review repeatable techniques from each worker. Read applicable skills before proposing new guidance and use `docs/SKILL_LIFECYCLE.md` to keep evidence-backed candidates in their project pending independent evaluation. Capture successful prerequisites and where the technique should stay inactive.
6. Publish within the assessed and authorized scope. Remove project facts, confidential material, raw inputs, and access details from general guidance. Confirm user preferences from direct statements.
