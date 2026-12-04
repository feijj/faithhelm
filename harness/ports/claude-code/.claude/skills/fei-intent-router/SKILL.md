---
name: fei-intent-router
description: Turn a substantive user goal into a source-backed intent map, bounded work packages, and independent acceptance. Trigger for deliverables, investigations, recovery, and sustained work. Skip direct factual lookups.
---

# Turn intent into work that can be checked

For a simple factual request, read the authoritative source and answer it directly. For substantive work, the COS keeps the user's original words and makes an Intent Map without forcing the user to write a detailed specification. Read the current project instructions and [work package brief guide](../../../fei-harness/docs/WORK_PACKAGE_BRIEFS.md).

1. **Outcome and use.** Determine the artifact or decision, the person or system that consumes it, and the actual entry point or handoff. State an inferred audience or preference as an assumption.
2. **Evidence.** Read original source, governing version, live interface, raw input, or reproducible failure. Mark claims as observed fact, confirmed decision, hypothesis, conflict, or unknown. State which observations could change the decision.
3. **Expert depth.** Ask what a practitioner would inspect, what input is closest to the original, which tools or methods can settle open issues, and what independent result would demonstrate success. Probe reversible empirical uncertainties. Keep consequential preference, scope, and permission with the user when their decision is required.
4. **Scope and decomposition.** Identify allowed reads and writes, exclusive owners, shared contracts, dependency completion conditions, and work that can proceed independently. Name a distinct verifier. Keep the smallest team that can do the work.
5. **Acceptance.** Use observable checks at the normal entry point, with failure conditions, compatibility and negative cases, outputs, and evidence paths. For writing, specify the reader, context, and action the piece needs to support.

Example: “Make the import handle the legacy file, and keep the output compatible.” Inspect both producer format versions and downstream consumers. Establish the unchanged output contract, identify the ambiguous input that needs a source or probe, and assign a separately reproducible check on both input paths.

Before editing a requested deliverable, record the original request, Scope Lock, model and COS session, work packages, checks, and applicable approval gates in the [Task Contract](../../../fei-harness/templates/TASK_CONTRACT.json). Create and start the task. Explain material assumptions in the delivered result.
