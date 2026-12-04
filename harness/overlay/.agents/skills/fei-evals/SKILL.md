---
name: fei-evals
description: Use to evaluate a new or changed Fei skill, prompt, role, route, verification workflow, or other harness behavior.
---
# Evaluate with observed behavior and artifacts

1. Define observable criteria before running. Include the historical failure, a relevant adversarial case, and a simple unaffected control. Use repeatable mechanical tests for schema, state, and evidence validity. For changes to briefing or dialogue, use the original user intent, actual brief versions, operative decisions, and observed worker behavior as evidence.
2. The COS delegates to Sol workers using the task's native dispatch plans. Use isolated native chats to run organic user tasks. Hold the fixture, prompt, resolved model pair, effort, tools, permissions, and acceptance constant when comparing variants. Preserve observed model selections, versions, run IDs, sample count, commands, operator intervention, and available costs.
3. Give candidates the task and normal project context. Keep evaluation criteria and other variants out of their input. Give the independent judge anonymized, shuffled outputs and one rubric. Grade tool trajectories and actual artifacts and avoid private-reasoning or self-report cues.
4. Rerun related historic failures and unaffected controls after material changes. Record PASS, FAIL, INCONCLUSIVE, or NOT_RUN per observed criterion, with receipt and coverage. Distinguish direct tests, a forward native trial, and a paired blinded comparison.
5. Follow `docs/SKILL_LIFECYCLE.md` before promotion. A single successful forward run covers its own fixture. Claims about reliability, relative improvement, or broader release require matching evidence and authorization.
