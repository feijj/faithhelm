---
name: fei-evals
description: Measure actual behavior after a Fei skill, prompt, role, routing, or verification-workflow change using isolated fixtures, negative controls, and independent judging.
---

# Judge outcomes from observable evidence

Use the [behavior cases](../../../fei-harness/evals/BEHAVIOR_CASES.md) and add a targeted fixture for the actual claim. Write the rubric privately in terms of actions, actual outputs, sources, state changes and negative controls. Use natural prompts and withhold the rubric and variant descriptions from candidates.

1. Compare the baseline and candidate in fresh sessions and clean, comparable workspaces. Hold the fixture, model, effort, tools, permissions and inputs fixed. Use earlier failures and at least one applicable case that should remain unaffected or bypass the workflow.
2. Preserve actual commands, tool events, model and session observations, outputs, artifacts, decisions, intervention and measured cost where available. Ask for reviewable decisions and evidence. Private reasoning is outside the test.
3. Have a separate judge evaluate shuffled anonymous runs. Inspect actual artifacts and independently reproduce important findings. Mark each criterion PASS, FAIL, INCONCLUSIVE, or NOT_RUN.
4. Record separate conclusions for file structure, simulated CLI guards, native Claude execution and matched comparisons. A single forward pass covers its fixture. Report comparative effects only when the controlled runs support them.

Keep raw trials local. Record the candidate version, commands, observations and verdict in the project run log. Recheck real discovery, usage and the original failure before releasing a skill change.
