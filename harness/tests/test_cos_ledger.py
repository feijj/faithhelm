import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
from task_ledger import GateError, Ledger


SPEC = {
    "objective": "Validate the fixture",
    "original_request": "原话第一行 \n  Preserve this indentation and trailing space. ",
    "orchestrator": "/root",
    "scope_lock": "Only the fixture.\n  No other files. ",
    "context": [{"source": "fixture", "status": "confirmed"}],
    "tools": ["python3 -B", "read local fixture"],
    "work_packages": [
        {
            "id": "W1",
            "goal": "Check the expected value 42",
            "ownership": ["tests/fixtures/value.txt"],
            "deliverables": ["evidence/fixture.log"],
            "acceptance": ["Run the fixture and compare its value against 42"],
            "required_level": "FUNCTIONALLY_VERIFIED",
        },
        {"id": "W2", "goal": "Check the input independently",
         "ownership": ["tests/fixtures/input.txt"], "deliverables": ["evidence/input.log"],
         "acceptance": ["Read the source and report its filename"],
         "role": "evidence_explorer", "model": "custom-model"},
    ],
    "acceptance_criteria": ["Preserve the original user request and return the actual check"],
    "approval_gates": ["external write"],
}


class CosLedgerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = self.root / "tasks"
        self.ledger = Ledger(self.store)
        self.task = self.ledger.create(SPEC)
        self.id = self.task["id"]
        self.artifact = self.root / "artifact.txt"
        self.artifact.write_text("42", encoding="utf-8")
        self.evidence = self.root / "evidence.txt"
        self.evidence.write_text("Fixture comparison exited 0", encoding="utf-8")

    def cli(self, *args):
        return subprocess.run(
            [sys.executable, "-B", str(TOOLS / "task_ledger.py"), "--store", str(self.store), *args],
            text=True, capture_output=True, check=False,
        )

    def test_cos_identity_cannot_execute_or_review(self):
        self.ledger.start(self.id)
        with self.assertRaisesRegex(GateError, "orchestrator"):
            self.ledger.assign(self.id, "W1", " /ROOT ")
        with self.assertRaisesRegex(GateError, "orchestrator"):
            self.ledger.delegate(self.id, "W1", " /ROOT ", "native-ref")
        self.ledger.delegate(self.id, "W1", "/root/worker", "native-ref-1")
        self.ledger.delegate(self.id, "W2", "/root/explorer", "native-ref-2")
        self.ledger.collect(self.id, "W1", self.artifact)
        second_artifact = self.root / "input.txt"
        second_artifact.write_text("Input was fixture.txt", encoding="utf-8")
        self.ledger.collect(self.id, "W2", second_artifact)
        with self.assertRaisesRegex(GateError, "orchestrator"):
            self.ledger.review(self.id, "W1", " /ROOT ", "PASS", self.evidence, "FUNCTIONALLY_VERIFIED")
        self.ledger.review(self.id, "W1", "/root/reviewer", "PASS", self.evidence, "FUNCTIONALLY_VERIFIED")
        self.ledger.review(self.id, "W2", "/root/reviewer", "PASS", self.evidence, "STRUCTURAL_ONLY")
        self.ledger.approve(self.id, "external write", "fixture-approver")
        self.assertEqual("COMPLETED", self.ledger.complete(self.id)["state"])

    def test_cos_packages_require_recorded_handoff(self):
        self.ledger.start(self.id)
        with self.assertRaisesRegex(GateError, "handoff"):
            self.ledger.assign(self.id, "W1", "/root/worker")
        with self.assertRaisesRegex(GateError, "handoff"):
            self.ledger.delegate(self.id, "W1", "/root/worker", " ")
        with self.assertRaisesRegex(GateError, "assigned"):
            self.ledger.collect(self.id, "W1", self.artifact)
        self.assertEqual("RUNNING", self.ledger.status(self.id)["state"])

    def test_brief_cli_preserves_original_scope_and_package_inputs_without_writing(self):
        path = self.store / f"{self.id}.json"
        recorded = path.read_bytes()
        result = self.cli("brief", self.id, "W1")
        self.assertEqual(0, result.returncode, result.stderr)
        prompt = result.stdout
        for value in (
            self.id, self.task["scope_id"], self.task["contract_sha256"],
            SPEC["objective"], SPEC["original_request"], SPEC["scope_lock"], "fixture",
            *SPEC["acceptance_criteria"], *SPEC["tools"], *SPEC["approval_gates"],
            "Check the expected value 42", "tests/fixtures/value.txt", "evidence/fixture.log",
            "Run the fixture and compare its value against 42", "FUNCTIONALLY_VERIFIED",
            "execution_worker", "latest visible Sol",
        ):
            with self.subTest(value=value):
                self.assertIn(value, prompt)
        self.assertNotIn("tests/fixtures/input.txt", prompt)
        self.assertEqual(prompt, self.cli("brief", self.id, "W1").stdout)
        self.assertEqual(recorded, path.read_bytes())
        second = self.cli("brief", self.id, "W2")
        self.assertEqual(0, second.returncode, second.stderr)
        self.assertIn("evidence_explorer", second.stdout)
        self.assertIn("custom-model", second.stdout)

    def test_brief_rejects_a_modified_ledger_contract(self):
        path = self.store / f"{self.id}.json"
        record = json.loads(path.read_text(encoding="utf-8"))
        record["contract"]["original_request"] = "Substituted request"
        path.write_text(json.dumps(record), encoding="utf-8")
        rejected = self.cli("brief", self.id, "W1")
        self.assertEqual(2, rejected.returncode)
        self.assertIn("contract changed", rejected.stderr)

    def test_shared_orchestrator_identity_is_immutable(self):
        self.ledger.start(self.id)
        path = self.store / f"{self.id}.json"
        record = json.loads(path.read_text(encoding="utf-8"))
        for location in ("mirror", "contract"):
            with self.subTest(location=location):
                edited = json.loads(json.dumps(record))
                if location == "mirror":
                    edited["orchestrator"] = "/new-id"
                else:
                    edited["contract"]["orchestrator"] = "/new-id"
                path.write_text(json.dumps(edited), encoding="utf-8")
                with self.assertRaisesRegex(GateError, "contract.*changed"):
                    self.ledger.delegate(self.id, "W1", "/root", "native-ref")

    def test_cos_requires_original_request_and_work_package_details(self):
        with self.assertRaisesRegex(GateError, "original_request"):
            self.ledger.create({key: value for key, value in SPEC.items() if key != "original_request"})
        for key in ("acceptance", "ownership", "deliverables", "role", "model"):
            with self.subTest(key=key), self.assertRaisesRegex(GateError, key):
                package = {**SPEC["work_packages"][0], key: []}
                self.ledger.create({**SPEC, "work_packages": [package]})
        with self.assertRaisesRegex(GateError, "orchestrator"):
            self.ledger.create({**SPEC, "orchestrator": " "})

    def test_legacy_contract_keeps_local_work_assignment_and_exact_contract(self):
        spec = {
            "objective": "Legacy task",
            "scope_lock": "Single local package",
            "work_packages": [{"id": "W1", "goal": "Local result"}],
            "acceptance_criteria": ["Local artifact and separate review"],
        }
        task_id = self.ledger.create(spec)["id"]
        self.ledger.start(task_id)
        self.ledger.assign(task_id, "W1", "/root")
        self.ledger.collect(task_id, "W1", self.artifact)
        self.ledger.review(task_id, "W1", "reviewer", "PASS", self.evidence, "STRUCTURAL_ONLY")
        task = self.ledger.complete(task_id)
        self.assertEqual(spec, task["contract"])
        self.assertEqual("COMPLETED", task["state"])
        result = self.cli("brief", task_id, "W1")
        self.assertEqual(0, result.returncode, result.stderr)
        self.assertIn("Single local package", result.stdout)


if __name__ == "__main__":
    unittest.main()
