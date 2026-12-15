# Reconcile three synthetic receipts

Run from the root of a project where you installed portable FaithHelm. Check the currency, group coverage and exact totals against the original receipts.

## Run the positive and negative controls

```sh
fixture=.faithhelm/examples/reconciliation
source_sha=6d1ee3d1939edfd46b703ff422bc71c9864ad4d6754531631298fb6b5340c261
python3 -B .faithhelm/faithhelm.py check data-reconciliation --source "$fixture/source.json" --source-sha256 "$source_sha" --candidate "$fixture/correct.json"
python3 -B .faithhelm/faithhelm.py check data-reconciliation --source "$fixture/source.json" --source-sha256 "$source_sha" --candidate "$fixture/incorrect.json"
```

The first command reports `PASS`, 3 source rows and 2 groups, and exits 0. The second reports `FAIL` because North's total differs from exact source recomputation, and exits 1. The positive file fixes that total at USD 20.00.
