#!/usr/bin/env python3
"""Run a temporary CLI task through independent processes and exercise stale evidence."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile

LEDGER = Path(__file__).resolve().with_name("task_ledger.py")


def check(condition, message):
    if not condition:
        raise AssertionError(message)


def call(store, arguments, expected_exit=0):
    result = subprocess.run(
        [sys.executable, "-B", str(LEDGER), "--store", str(store), *arguments],
        text=True, capture_output=True, check=False,
    )
    check(result.returncode == expected_exit,
          f"{arguments} returned {result.returncode}, expected {expected_exit}: {result.stderr}")
    if expected_exit == 2:
        check("GATE REJECTED" in result.stderr, f"Expected a gate rejection: {result.stderr}")
        print("EXPECTED REJECTION", result.stderr.strip())
        return None
    return json.loads(result.stdout)


def run_check(artifact, receipt):
    code = (
        "from pathlib import Path\n"
        "import sys\n"
        "value = Path(sys.argv[1]).read_text().strip()\n"
        "if value != '42':\n"
        "    sys.exit(f'unexpected result: {value}')\n"
        "print('fixed-fixture result matched expected integer 42')\n"
    )
    report = subprocess.run(
        [sys.executable, "-c", code, str(artifact)],
        text=True, capture_output=True, check=False,
    )
    receipt.write_text(report.stdout + report.stderr, encoding="utf-8")
    return report.returncode


def produce_fixture(artifact, factor):
    code = (
        "from pathlib import Path; import sys; "
        "Path(sys.argv[1]).write_text(str(6 * int(sys.argv[2])))"
    )
    subprocess.run([sys.executable, "-c", code, str(artifact), str(factor)], check=True)


def main():
    with tempfile.TemporaryDirectory(prefix="fei-harness-smoke-") as tmp:
        root = Path(tmp)
        store = root / "tasks"
        spec = root / "contract.json"
        spec.write_text(json.dumps({
            "objective": "Exercise the task ledger across separate CLI processes",
            "scope_lock": "Use a synthetic arithmetic artifact inside a temporary directory",
            "acceptance_criteria": ["A separately checked result matches the fixed fixture"],
            "work_packages": [{"id": "W1", "goal": "Produce the result fixture"}],
        }), encoding="utf-8")
        created = call(store, ["create", "--spec", str(spec)])
        task_id = created["task_id"]
        print("CREATED", task_id)
        call(store, ["start", task_id])
        call(store, ["delegate", task_id, "W1", "--worker", "fixture-worker", "--ref", "synthetic-handoff"])
        recovered_list = call(store, ["list"])
        check(recovered_list[0]["id"] == task_id
              and recovered_list[0]["effective_state"] == "DELEGATED", "Delegation must survive a fresh process")
        call(store, ["complete", task_id], expected_exit=2)

        artifact = root / "result.txt"
        produce_fixture(artifact, factor=6)
        call(store, ["collect", task_id, "W1", "--file", str(artifact)])
        call(store, ["complete", task_id], expected_exit=2)

        receipt = root / "verification.txt"
        review = ["review", task_id, "W1", "--reviewer", "fixture-verifier",
                  "--evidence", str(receipt), "--level", "STRUCTURAL_ONLY"]
        call(store, [*review, "--verdict", "PASS"], expected_exit=2)
        check(run_check(artifact, receipt) != 0, "Verifier accepted a deliberately wrong artifact")
        failed = call(store, [*review, "--verdict", "FAIL"])
        check(failed["state"] == "BLOCKED", "Expected failed review to block the task")
        call(store, ["complete", task_id], expected_exit=2)
        call(store, ["retry", task_id, "W1"])
        produce_fixture(artifact, factor=7)
        call(store, ["delegate", task_id, "W1", "--worker", "fixture-worker", "--ref", "synthetic-retry"])
        call(store, ["collect", task_id, "W1", "--file", str(artifact)])
        check(run_check(artifact, receipt) == 0, "Verifier rejected the corrected artifact")
        call(store, [*review, "--verdict", "PASS"])
        completed = call(store, ["complete", task_id])
        check(completed["state"] == "COMPLETED", "Expected fresh completion across processes")

        receipt.write_text("manually changed after completion\n", encoding="utf-8")
        stale = call(store, ["status", task_id])
        check(stale["effective_state"] == "VERIFYING", "An edited receipt must invalidate completion")
        call(store, ["reopen", task_id, "--reason", "Changed receipt"])
        call(store, ["complete", task_id], expected_exit=2)

        check(run_check(artifact, receipt) == 0, "Verifier rejected the repeated check")
        call(store, [*review, "--verdict", "PASS"])
        recovered = call(store, ["complete", task_id])
        check(recovered["state"] == "COMPLETED", "Expected completion with fresh evidence")
        audit = call(store, ["audit", task_id])
        print("AUDIT EVENTS", ", ".join(event["action"] for event in audit["events"]))
        print("SMOKE PASS | synthetic CLI and fixture only | live Codex behavior NOT_RUN")


if __name__ == "__main__":
    main()
