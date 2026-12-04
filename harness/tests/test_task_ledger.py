from __future__ import annotations
import json
from pathlib import Path
import os
import subprocess
import tempfile
import unittest
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from task_ledger import GateError, Ledger

SPEC = {
    "objective": "Produce a tested generic workflow result",
    "scope_lock": "Build and verify a generic workflow result without changing the goal",
    "work_packages": [{"id": "W1", "goal": "Deliver a verifiable artifact", "acceptance": ["real file and separate review"]}],
    "acceptance_criteria": ["artifact and independent evidence"],
    "approval_gates": [],
}


class TaskLedgerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.ledger = Ledger(self.root / "tasks")
        self.task = self.ledger.create(SPEC)
        self.id = self.task["id"]
        self.file = self.root / "result.txt"
        self.file.write_text("Actual verifiable result\n", encoding="utf-8")
        self.proof = self.root / "proof.txt"
        self.proof.write_text("Verifier ran an actual observable check: PASS\n", encoding="utf-8")

    def _delegate(self):
        self.ledger.start(self.id)
        self.ledger.delegate(self.id, "W1", "worker-1", "accepted-with-reference")

    def _collect(self):
        self._delegate()
        self.ledger.collect(self.id, "W1", self.file)

    def _review(self):
        self._collect()
        self.ledger.review(self.id, "W1", "verifier-1", "PASS", self.proof, "STRUCTURAL_ONLY")

    def test_initial_state(self):
        self.assertEqual("CREATED", self.ledger.status(self.id)["state"])

    def test_delegated_only_cannot_complete(self):
        self._delegate()
        with self.assertRaises(GateError):
            self.ledger.complete(self.id)
        self.assertEqual("DELEGATED", self.ledger.status(self.id)["state"])

    def test_collect_before_delegate_rejected(self):
        with self.assertRaises(GateError):
            self.ledger.collect(self.id, "W1", self.file)

    def test_missing_file_rejected(self):
        self._delegate()
        with self.assertRaises(GateError):
            self.ledger.collect(self.id, "W1", self.root / "missing.txt")

    def test_review_required(self):
        self._collect()
        with self.assertRaises(GateError):
            self.ledger.complete(self.id)

    def test_self_review_rejected(self):
        self._collect()
        with self.assertRaises(GateError):
            self.ledger.review(self.id, "W1", "worker-1", "PASS", self.proof, "STRUCTURAL_ONLY")

    def test_evidence_required(self):
        self._collect()
        with self.assertRaises(GateError):
            self.ledger.review(self.id, "W1", "verifier-1", "PASS", self.root / "missing.txt", "STRUCTURAL_ONLY")

    def test_accepted_package_cannot_be_reviewed_without_artifact(self):
        self._delegate()
        with self.assertRaises(GateError):
            self.ledger.review(self.id, "W1", "verifier-1", "PASS", self.proof, "STRUCTURAL_ONLY")

    def test_artifact_cannot_be_its_own_review_evidence(self):
        self._collect()
        with self.assertRaises(GateError):
            self.ledger.review(self.id, "W1", "verifier-1", "PASS", self.file, "STRUCTURAL_ONLY")

    def test_inconclusive_cannot_pass(self):
        self._collect()
        with self.assertRaises(GateError):
            self.ledger.review(self.id, "W1", "verifier-1", "PASS", self.proof, "INCONCLUSIVE")

    def test_link_or_copy_of_artifact_cannot_count_as_review_evidence(self):
        self._collect()
        alias = self.root / "hardlink.txt"
        os.link(self.file, alias)
        copy = self.root / "copy.txt"
        copy.write_bytes(self.file.read_bytes())
        for path in (alias, copy):
            with self.subTest(path=path.name), self.assertRaises(GateError):
                self.ledger.review(self.id, "W1", "verifier-1", "PASS", path, "STRUCTURAL_ONLY")

    def test_local_assignment_requires_independent_review(self):
        self.ledger.start(self.id)
        self.ledger.assign(self.id, "W1", "parent-orchestrator")
        collected = self.ledger.collect(self.id, "W1", self.file)
        self.assertEqual("COLLECTED", collected["state"])
        verifying = self.ledger.begin_review(self.id, "W1")
        self.assertEqual("VERIFYING", verifying["state"])
        with self.assertRaises(GateError):
            self.ledger.review(self.id, "W1", "parent-orchestrator", "PASS", self.proof, "STRUCTURAL_ONLY")
        with self.assertRaises(GateError):
            self.ledger.complete(self.id)
        self.ledger.review(self.id, "W1", "verifier-1", "PASS", self.proof, "STRUCTURAL_ONLY")
        self.assertEqual("COMPLETED", self.ledger.complete(self.id)["state"])

    def test_source_receipt_cannot_satisfy_functional_requirement(self):
        task = self.ledger.create({**SPEC, "work_packages": [
            {**SPEC["work_packages"][0], "required_level": "FUNCTIONALLY_VERIFIED"},
        ]})
        self.id = task["id"]
        self._collect()
        for level in ("STRUCTURAL_ONLY", "SOURCE_VERIFIED"):
            with self.subTest(level=level), self.assertRaises(GateError):
                self.ledger.review(self.id, "W1", "verifier-1", "PASS", self.proof, level)
        self.ledger.review(self.id, "W1", "verifier-1", "PASS", self.proof, "FUNCTIONALLY_VERIFIED")
        self.assertEqual("COMPLETED", self.ledger.complete(self.id)["state"])

    def test_passing_review_allows_structural_completion(self):
        self._review()
        t = self.ledger.complete(self.id)
        self.assertEqual("COMPLETED", t["state"])
        self.assertEqual("STRUCTURAL_ONLY", t["work_packages"][0]["review"]["level"])
        self.assertEqual("COMPLETED", t["events"][-1]["action"])

    def test_tampered_result_blocks_completion(self):
        self._review()
        self.file.write_text("changed after review", encoding="utf-8")
        with self.assertRaises(GateError):
            self.ledger.complete(self.id)

    def test_tampered_evidence_blocks_completion(self):
        self._review()
        self.proof.write_text("changed after review", encoding="utf-8")
        with self.assertRaises(GateError):
            self.ledger.complete(self.id)

    def test_modified_secondary_artifact_invalidates_package(self):
        self._delegate()
        second = self.root / "additional-package-output.txt"
        second.write_text("Initial secondary output", encoding="utf-8")
        self.ledger.collect(self.id, "W1", [self.file, second])
        self.ledger.review(self.id, "W1", "verifier-1", "PASS", self.proof, "STRUCTURAL_ONLY")
        second.write_text("Edited secondary output", encoding="utf-8")
        self.assertEqual("artifact", self.ledger.status(self.id)["stale_packages"]["W1"])
        with self.assertRaises(GateError):
            self.ledger.complete(self.id)

    def test_completed_evidence_change_is_detected_after_restart_and_requires_review(self):
        self._review()
        self.ledger.complete(self.id)
        self.proof.write_text("changed after completion", encoding="utf-8")
        restarted = Ledger(self.root / "tasks")
        stale = restarted.status(self.id)
        self.assertEqual("VERIFYING", stale["effective_state"])
        self.assertEqual("evidence", stale["stale_packages"]["W1"])
        restarted.reopen(self.id, "Evidence was edited")
        with self.assertRaises(GateError):
            restarted.complete(self.id)
        restarted.review(self.id, "W1", "verifier-1", "PASS", self.proof, "STRUCTURAL_ONLY")
        self.assertEqual("COMPLETED", restarted.complete(self.id)["state"])

    def test_completed_artifact_change_requires_recollection_and_review(self):
        self._review()
        self.ledger.complete(self.id)
        self.file.write_text("changed worker artifact", encoding="utf-8")
        stale = self.ledger.status(self.id)
        self.assertEqual("VERIFYING", stale["effective_state"])
        self.assertEqual("artifact", stale["stale_packages"]["W1"])
        self.ledger.reopen(self.id, "Artifact was edited")
        with self.assertRaises(GateError):
            self.ledger.complete(self.id)
        with self.assertRaises(GateError):
            self.ledger.review(self.id, "W1", "verifier-1", "PASS", self.proof, "STRUCTURAL_ONLY")
        self.ledger.collect(self.id, "W1", self.file)
        self.proof.write_text("independent receipt for edited artifact", encoding="utf-8")
        self.ledger.review(self.id, "W1", "verifier-1", "PASS", self.proof, "STRUCTURAL_ONLY")
        self.assertEqual("COMPLETED", self.ledger.complete(self.id)["state"])

    def test_failed_review_blocks_and_retry(self):
        self._collect()
        self.ledger.review(self.id, "W1", "verifier-1", "FAIL", self.proof, "STRUCTURAL_ONLY")
        self.assertEqual("BLOCKED", self.ledger.status(self.id)["state"])
        self.ledger.retry(self.id, "W1")
        self.assertEqual("RUNNING", self.ledger.status(self.id)["state"])
        self.ledger.delegate(self.id, "W1", "worker-1", "second-real-handoff")
        self.ledger.collect(self.id, "W1", self.file)
        self.ledger.review(self.id, "W1", "verifier-1", "PASS", self.proof, "STRUCTURAL_ONLY")
        self.assertEqual("COMPLETED", self.ledger.complete(self.id)["state"])

    def test_explicit_block_keeps_failure_state(self):
        self._delegate()
        self.ledger.block(self.id, "external status cannot be checked")
        self.assertEqual("BLOCKED", self.ledger.status(self.id)["state"])
        with self.assertRaises(GateError):
            self.ledger.complete(self.id)

    def test_resume_restores_delegation_after_external_block(self):
        self._delegate()
        self.ledger.block(self.id, "Lost access to worker")
        restarted = Ledger(self.root / "tasks")
        task = restarted.resume(self.id)
        self.assertEqual("DELEGATED", task["state"])
        self.assertEqual("accepted-with-reference", task["work_packages"][0]["handoff_ref"])
        with self.assertRaises(GateError):
            restarted.complete(self.id)

    def test_scope_lock_is_immutable(self):
        path = self.root / "tasks" / f"{self.id}.json"
        task = json.loads(path.read_text(encoding="utf-8"))
        task["scope_lock"] = "drifted objective"
        path.write_text(json.dumps(task), encoding="utf-8")
        with self.assertRaises(GateError):
            self.ledger.status(self.id)

    def test_acceptance_cannot_be_weakened_outside_ledger(self):
        path = self.root / "tasks" / f"{self.id}.json"
        task = json.loads(path.read_text(encoding="utf-8"))
        task["acceptance_criteria"] = ["accept a handoff acknowledgement"]
        path.write_text(json.dumps(task), encoding="utf-8")
        with self.assertRaises(GateError):
            self.ledger.status(self.id)

    def test_cold_restart_retains_state_and_audit(self):
        self._review()
        restarted = Ledger(self.root / "tasks")
        self.assertEqual("VERIFYING", restarted.status(self.id)["state"])
        self.assertGreaterEqual(len(restarted.status(self.id)["events"]), 5)
        self.assertEqual("COMPLETED", restarted.complete(self.id)["state"])

    def test_required_approval_gate_blocks_completion(self):
        t = self.ledger.create({**SPEC, "approval_gates": ["explicit_release_approval"]})
        self.id = t["id"]
        self._review()
        with self.assertRaises(GateError):
            self.ledger.complete(self.id)
        self.ledger.approve(self.id, "explicit_release_approval", "human-approval-on-record")
        self.assertEqual("COMPLETED", self.ledger.complete(self.id)["state"])

    def test_two_packages_incremental_collect_and_review(self):
        t = self.ledger.create({**SPEC, "work_packages": [
            {"id": "W1", "goal": "First isolated result"},
            {"id": "W2", "goal": "Second isolated result"},
        ]})
        task_id = t["id"]
        self.ledger.start(task_id)
        self.ledger.delegate(task_id, "W1", "worker-a", "ref-a")
        self.ledger.delegate(task_id, "W2", "worker-b", "ref-b")
        self.ledger.collect(task_id, "W1", self.file)
        with self.assertRaises(GateError):
            self.ledger.complete(task_id)
        second = self.root / "second.txt"
        second.write_text("Second actual artifact", encoding="utf-8")
        self.ledger.collect(task_id, "W2", second)
        with self.assertRaises(GateError):
            self.ledger.review(task_id, "W1", "worker-b", "PASS", self.proof, "STRUCTURAL_ONLY")
        self.ledger.review(task_id, "W1", "reviewer-a", "PASS", self.proof, "STRUCTURAL_ONLY")
        with self.assertRaises(GateError):
            self.ledger.complete(task_id)
        second_proof = self.root / "second-proof.txt"
        second_proof.write_text("Independent observable check for second package: PASS", encoding="utf-8")
        self.ledger.review(task_id, "W2", "reviewer-b", "PASS", second_proof, "STRUCTURAL_ONLY")
        self.assertEqual("COMPLETED", self.ledger.complete(task_id)["state"])

    def test_previous_reviewer_cannot_join_retry_as_worker_under_case_alias(self):
        task = self.ledger.create({**SPEC, "work_packages": [
            {"id": "W1", "goal": "First result"}, {"id": "W2", "goal": "Second result"},
        ]})
        task_id = task["id"]
        self.ledger.start(task_id)
        self.ledger.assign(task_id, "W1", "worker-1")
        self.ledger.assign(task_id, "W2", "worker-2")
        second = self.root / "second.txt"
        second.write_text("The second result needs revision", encoding="utf-8")
        self.ledger.collect(task_id, "W1", self.file)
        self.ledger.collect(task_id, "W2", second)
        self.ledger.review(task_id, "W1", "Verifier-One", "PASS", self.proof, "STRUCTURAL_ONLY")
        second_proof = self.root / "second-proof.txt"
        second_proof.write_text("Failure reproduced in second result", encoding="utf-8")
        self.ledger.review(task_id, "W2", "Verifier-Two", "FAIL", second_proof, "STRUCTURAL_ONLY")
        self.ledger.retry(task_id, "W2")
        with self.assertRaises(GateError):
            self.ledger.assign(task_id, "W2", "verifier-one")

    def test_concurrent_cli_writes_preserve_both_package_assignments(self):
        task = self.ledger.create({**SPEC, "work_packages": [
            {"id": "W1", "goal": "First independent work"}, {"id": "W2", "goal": "Second independent work"},
        ]})
        task_id = task["id"]
        self.ledger.start(task_id)
        processes = []
        cli = [sys.executable, "-B", str(Path(__file__).resolve().parents[1] / "tools/task_ledger.py"),
               "--store", str(self.root / "tasks")]
        for number in (1, 2):
            process = subprocess.Popen(
                [*cli, "delegate", task_id, f"W{number}", "--worker", f"worker-{number}", "--ref", f"ref-{number}"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            )
            self.addCleanup(process.wait, 10)
            processes.append(process)
        for process in processes:
            _, error = process.communicate(timeout=10)
            self.assertEqual(0, process.returncode, error)
        restored = Ledger(self.root / "tasks").status(task_id)
        self.assertEqual(["worker-1", "worker-2"], [package["worker"] for package in restored["work_packages"]])
        self.assertEqual(2, sum(event["action"] == "DELEGATED" for event in restored["events"]))

    def test_explicit_terminal_failure_and_inconclusive(self):
        t = self.ledger.stop(self.id, "INCONCLUSIVE", "missing external verification tools")
        self.assertEqual("INCONCLUSIVE", t["state"])
        with self.assertRaises(GateError):
            self.ledger.complete(self.id)
        t2 = self.ledger.create(SPEC)
        self.ledger.stop(t2["id"], "FAILED", "reproducible critical fault")
        self.assertEqual("FAILED", self.ledger.status(t2["id"])["state"])

    def test_contract_cannot_be_empty(self):
        with self.assertRaises(GateError):
            self.ledger.create({"objective": "test"})


if __name__ == "__main__":
    unittest.main()
