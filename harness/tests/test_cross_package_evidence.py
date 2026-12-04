from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from task_ledger import GateError, Ledger


class CrossPackageEvidenceTests(unittest.TestCase):
    def setUp(self):
        workspace = TemporaryDirectory()
        self.addCleanup(workspace.cleanup)
        self.root = Path(workspace.name)
        self.ledger = Ledger(self.root / "ledger")
        self.task_id = self.ledger.create({
            "objective": "Verify two work packages independently",
            "scope_lock": "Collect and review two artifacts",
            "acceptance_criteria": ["Each package has independent verification evidence"],
            "work_packages": [
                {"id": "W1", "goal": "Deliver the first artifact"},
                {"id": "W2", "goal": "Deliver the second artifact"},
            ],
        })["id"]
        first = self.root / "first.txt"
        second = self.root / "second.txt"
        self.first_proof = self.root / "first-review.txt"
        first.write_text("First artifact", encoding="utf-8")
        second.write_text("Second artifact", encoding="utf-8")
        self.first_proof.write_text("Independent review of first artifact", encoding="utf-8")
        self.ledger.start(self.task_id)
        self.ledger.delegate(self.task_id, "W1", "worker-one", "handoff-one")
        self.ledger.delegate(self.task_id, "W2", "worker-two", "handoff-two")
        self.ledger.collect(self.task_id, "W1", first)
        self.ledger.collect(self.task_id, "W2", second)
        self.ledger.review(self.task_id, "W1", "reviewer", "PASS", self.first_proof, "STRUCTURAL_ONLY")
        second.write_text("Revised second artifact", encoding="utf-8")
        self.ledger.retry(self.task_id, "W2")
        self.second = second

    def test_recollection_rejects_another_packages_review_evidence(self):
        with self.assertRaises(GateError):
            self.ledger.collect(self.task_id, "W2", self.first_proof)

        self.ledger.collect(self.task_id, "W2", self.second)
        second_proof = self.root / "second-review.txt"
        second_proof.write_text("Independent review of revised second artifact", encoding="utf-8")
        self.ledger.review(self.task_id, "W2", "reviewer", "PASS", second_proof, "STRUCTURAL_ONLY")
        self.assertEqual("COMPLETED", self.ledger.complete(self.task_id)["state"])

    def test_recollection_rejects_a_copy_of_another_packages_review_evidence(self):
        duplicate = self.root / "copy.txt"
        duplicate.write_bytes(self.first_proof.read_bytes())
        with self.assertRaises(GateError):
            self.ledger.collect(self.task_id, "W2", duplicate)
