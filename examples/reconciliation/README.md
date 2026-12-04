# Reconcile three synthetic receipts

Run from the root of a project where you installed portable FaithHelm. The bundled `contract.md` supplies the request, Scope Lock, frozen evidence and acceptance criteria. `prompt.txt` is the worker handoff.

## Run the positive and negative controls

```sh
fixture=.faithhelm/examples/reconciliation
source_sha=6d1ee3d1939edfd46b703ff422bc71c9864ad4d6754531631298fb6b5340c261
python3 -B .faithhelm/faithhelm.py check data-reconciliation --source "$fixture/source.json" --source-sha256 "$source_sha" --candidate "$fixture/correct.json"
python3 -B .faithhelm/faithhelm.py check data-reconciliation --source "$fixture/source.json" --source-sha256 "$source_sha" --candidate "$fixture/incorrect.json"
```

The first command reports `PASS`, 3 source rows and 2 groups, and exits 0. The second reports `FAIL` because North's total differs from exact source recomputation, and exits 1. The positive file fixes that total at USD 20.00.

## Record the handoff

Choose a fresh task ID if you already used `receipts-01`. Record the validator hash from `.faithhelm/CHECKERS.json` in this task's contract copy.

```sh
mkdir -p .faithhelm/tasks/receipts-01
cp -n "$fixture/contract.md" .faithhelm/tasks/receipts-01/contract.md
python3 -B .faithhelm/faithhelm.py prepare-prompt --task receipts-01 --id assign-w1 --to worker --file "$fixture/prompt.txt"
(set -C; python3 -B .faithhelm/faithhelm.py prompt-payload --task receipts-01 --id assign-w1 > .faithhelm/tasks/receipts-01/assign-w1.txt)
cmp "$fixture/prompt.txt" .faithhelm/tasks/receipts-01/assign-w1.txt
```

Open `.faithhelm/tasks/receipts-01/TEAM_CHAT.md` to see the prepared prompt. The demo stops at `prepared` unless you actually send a message. If you do hand off a real exercise, send the exact payload and record the actual provider observation using `record-outcome`. A second execution of the same `prepare-prompt` command preserves the first record.

## Review a real handoff

1. Give an actual worker the frozen bundle, original CSV and task brief. Ask for a fresh candidate path and a check receipt. The supplied `correct.json` and `incorrect.json` are controls for the example.
2. Collect the actual candidate hash, validator hash and output. Assign a distinct verifier or human reviewer to compare the frozen bundle with the original CSV and recompute the totals independently. In cents, North is `1999 + 1 = 2000` for two receipts and South is `-450` for one receipt. The reviewer should derive those values from the CSV and record the source, selection, method, actual candidate hash and verdict.
3. The verifier can also rerun the portable check against the exact returned candidate with `--candidate-sha256` and `--checker-sha256` from the worker's receipt. The COS checks that both receipts refer to the file actually being delivered. The synthetic controls demonstrate machine behavior. A real reviewer is needed to record independent acceptance.
