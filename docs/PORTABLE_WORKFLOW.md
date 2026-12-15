# Trusted Engineering in practice

Choose checks that could change the decision. These are examples, not a required sequence or report template.

| Claim | A check that might disprove it | Limit |
| --- | --- | --- |
| An export works | Use the normal export command and reopen the output in the target reader. Include missing input and a previous valid example. | A successful exit alone says little about the file. |
| A growth estimate holds | Rebuild the calculation from dated inputs. Vary the assumption with the largest effect and find the reversal point. | A scenario is not a forecast. |
| A fix prevents a regression | Reproduce the original symptom, run the same case after the fix and test a neighboring case. | An isolated test does not establish production behavior. |
| A decision received independent review | Check what the reviewer actually examined, including version, scope and disagreements. | A second pass by the author is a self-check. |

Keep sensitive evidence within its authorized project. Record the shortest reproducible path from the source to the finding. If blocked, name the missing access or observation, finish unaffected work and qualify the conclusion. Revisit the claim if inputs or outputs change. Prefer a reliable test or a simpler interface to another permanent instruction.
