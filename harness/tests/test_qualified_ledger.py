"""Regression tests for the version 2 gate at the ledger CLI boundary."""

from copy import deepcopy
from hashlib import sha256
import json
import unittest

import test_team_runtime as native
import test_trust_ledger as inventory
from qualified_checks import PROFILES
from task_ledger import GateError, Ledger


class QualifiedLedgerTests(unittest.TestCase):
    receipt = native.TeamRuntimeTests.receipt
    rollouts = native.TeamRuntimeTests.rollouts
    register_route = native.TeamRuntimeTests.register_route
    cli = inventory.TrustLedgerTests.cli
    started = inventory.TrustLedgerTests.started
    registered = inventory.TrustLedgerTests.registered
    delegated = inventory.TrustLedgerTests.delegated
    verify = inventory.TrustLedgerTests.verify

    def setUp(self):
        native.TeamRuntimeTests.setUp(self)
        self.root = self.root.resolve()
        self.store = self.root / "store"
        self.ledger = Ledger(self.store, self.root)
        self.spec = self.template("data-reconciliation")
        self.profile = self.spec["trust"]
        self.source = self.root / self.profile["input"]
        self.source.parent.mkdir(parents=True)
        self.source.write_text(json.dumps({
            "schema_version": 1, "provenance": [{
                "ref": "fixture", "sha256": "a" * 64, "selection": "Unique source rows.",
            }],
            "group_columns": ["desk"], "measure": "amount", "unit": "USD", "scale": 2,
            "rows": [
                {"row_id": "first", "key": ["A"], "amount": "15.11"},
                {"row_id": "second", "key": ["A"], "amount": "-7.20"},
            ],
        }), encoding="utf-8")
        self.spec["context"][0].update(observed_at="2026-12-04", sha256=sha256(self.source.read_bytes()).hexdigest())
        self.candidate = self.root / self.profile["artifact"]
        self.candidate.parent.mkdir(parents=True)
        self.write_candidate("7.90")
        self.destination = self.root / self.profile["delivery"]
        self.work_receipt = self.root / self.spec["work_packages"][0]["deliverables"][1]
        self.work_receipt.write_text("Method and provenance receipt.\n")
        self.proof = self.root / "independent.txt"
        self.proof.write_text("First independent review of the fixture.\n")

    @staticmethod
    def template(name):
        path = native.TOOLS.parent / "templates" / (name.upper().replace("-", "_") + "_TASK_CONTRACT.json")
        return json.loads(path.read_bytes())

    def write_candidate(self, total):
        self.candidate.write_text(json.dumps({
            "schema_version": 1, "group_columns": ["desk"], "measure": "amount", "unit": "USD",
            "groups": [{"key": ["A"], "count": 2, "total": total}],
        }), encoding="utf-8")

    def collect(self):
        return self.cli("collect", self.id, "W1", "--file", str(self.candidate), "--file", str(self.work_receipt))

    def review(self, reviewer, route, *, ok=True):
        return self.cli("review", self.id, "W1", "--actor", "/root", "--reviewer", reviewer,
                        "--routing-id", route, "--verdict", "PASS", "--level", "FUNCTIONALLY_VERIFIED",
                        "--evidence", str(self.proof), ok=ok)

    def check(self, *, ok=True):
        return self.cli("run-check", self.id, self.profile["task_class"], "--actor", "/root", ok=ok)

    def test_wrong_result_blocks_completion_then_exact_repair_publishes(self):
        self.started()
        self.delegated()
        self.collect()
        initial_route = self.registered("/root/verifier", "native-verifier", "verifier")
        self.review("/root/verifier", initial_route)
        self.assertIn("has no completed run", self.cli("complete", self.id, "--actor", "/root", ok=False).stderr)
        failure = json.loads(self.check(ok=False).stdout)
        self.assertEqual("BLOCKED", failure["state"])
        self.assertIn("candidate group total differs", failure["reason"])
        self.assertIn("completion blocked", self.cli("complete", self.id, "--actor", "/root", ok=False).stderr)
        self.assertFalse(self.destination.exists())
        self.cli("resume", self.id)
        self.write_candidate("7.91")
        self.cli("retry", self.id, "W1")
        self.collect()
        self.check()
        next_route = self.registered("/root/next", "native-next", "verifier")
        self.assertIn("independent proof must be refreshed", self.review("/root/next", next_route, ok=False).stderr)
        self.proof.write_text("Independently recomputed 15.11 minus 7.20 as 7.91.\n")
        self.review("/root/next", next_route)
        self.assertEqual("VERIFIED", json.loads(self.verify().stdout)["state"])
        self.cli("deliver", self.id, "--actor", "/root")
        self.assertEqual(self.candidate.read_bytes(), self.destination.read_bytes())
        audit = json.loads(self.cli("audit", self.id).stdout)
        self.assertEqual("DELIVERED", audit["effective_state"])
        check_logs = [event["details"] for event in audit["events"] if event["action"] == "TRUST_CHECK_FINISHED"]
        self.assertEqual(["FAIL", "PASS"], [log["status"] for log in check_logs])
        self.assertEqual({"groups": 1, "scale": 2, "source_rows": 2}, check_logs[-1]["evidence"])
        self.assertEqual(64, len(check_logs[-1]["implementation_sha256"]))
        self.destination.write_bytes(b"tampered")
        audit = json.loads(self.cli("audit", self.id, ok=False).stdout)
        self.assertIn("delivered artifact changed", audit["trust_issues"]["delivery"])

    def test_admission_checks_profile_templates_and_rejects_namespace_downgrade(self):
        observed = json.loads(self.cli("qualified-profiles").stdout)
        self.assertIn("release-inventory", observed)
        for profile in PROFILES:
            source = self.template(profile)
            path = self.root / source["trust"]["input"]
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"{}\n")
            source["context"][0].update(observed_at="2026-12-04", sha256=sha256(path.read_bytes()).hexdigest())
            with self.subTest(profile=profile):
                self.ledger.create(source)
                ordinary = deepcopy(source)
                del ordinary["trust"]
                ordinary["work_packages"][0]["deliverables"][0] = "ARTIFACTS/temp/../FOUR-GATES/wrong.txt"
                with self.assertRaisesRegex(GateError, "require the registered trust profile"):
                    self.ledger.create(ordinary)
                wrong = deepcopy(source)
                wrong["trust"]["artifact"] += ".txt"
                with self.assertRaisesRegex(GateError, "expected a named"):
                    self.ledger.create(wrong)

    def test_source_drift_blocks_check_before_candidate_execution(self):
        self.started()
        self.source.write_bytes(b'{"changed": true}\n')
        check = json.loads(self.check(ok=False).stdout)
        self.assertIn("differs from the frozen source FACT", check["reason"])
        audit = json.loads(self.cli("audit", self.id, ok=False).stdout)
        latest = audit["events"][-1]["details"]
        self.assertIsNone(latest["exit_code"])
        self.assertIsNone(latest["artifact"])


if __name__ == "__main__":
    unittest.main()
