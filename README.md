# FaithHelm

Trusted Engineering for work with AI. Define success in terms the user can observe, test a plausible failure, and make each claim only as strong as the evidence.

The [short instruction](integrations/portable-rule.md) works on its own. The host manages collaboration, tools, models and permissions. FaithHelm does not assign people, select providers, turn a task into a team process, or log conversations. The same quality standard applies whether you work alone or with others.

## Start small

1. For a change to a price calculation, state the currency and rounding rule. Try an amount on the boundary and one just outside it.
2. Exercise the entry point the user relies on. Compare the invoice with an independently calculated total. Check that an unaffected invoice still matches.
3. Report the version, observations and remaining uncertainty. If a discrepancy recurs, add the smallest test that would catch it.

[Applying the principles](docs/PORTABLE_WORKFLOW.md) · [Client setup and migration](docs/CLIENT_SETUP.md) · [Optional evidence checks](docs/PORTABLE_CHECKS.md)

## Local checks

The optional Python tools validate specific bounded SQLite, decimal reconciliation, source claim and PDF fixtures. They run locally and need no model credentials. They make no judgment about the suitability of selected sources.

Run from the repository root with Python 3.9+ on macOS or Linux. PDF tests require Poppler.

```sh
python3 -B -m unittest discover -s tests
python3 -B -m unittest discover -s harness/tests
```

The design draws on Lauren Tan's [engineering talk](https://ai.engineer/code/2026/talks/lauren-tan). Improve the design first, automate repeatable checks, then verify the result in use.
