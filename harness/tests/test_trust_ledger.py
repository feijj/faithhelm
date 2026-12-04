"""Regression coverage of the real ledger CLI and registered release-inventory checker."""

from concurrent.futures import ThreadPoolExecutor
import json
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

import test_team_runtime as native
from test_trust_checks import candidate_for
from task_ledger import GateError, Ledger
from trust_checks import CHECK_ID, RELEASE_PATH


class TrustLedgerTests(unittest.TestCase):
    def setUp(self):
        native.TeamRuntimeTests.setUp(self)
        self.root = self.root.resolve()
        self.store = self.root / "store"
        self.ledger = Ledger(self.store, self.root)
        template = native.TOOLS.parent / "templates/RELEASE_INVENTORY_TASK_CONTRACT.json"
        self.spec = json.loads(template.read_text(encoding="utf-8"))
        self.profile = self.spec["trust"]
        self.source = self.root / RELEASE_PATH
        self.source.parent.mkdir()
        with ZipFile(self.source, "w") as archive:
            archive.writestr("release/README.md", "Known packaged contents.")
        self.candidate = self.root / self.profile["artifact"]
        self.candidate.parent.mkdir(parents=True)
        self.write_candidate()
        self.destination = self.root / self.profile["delivery"]
        self.work_receipt = self.root / self.spec["work_packages"][0]["deliverables"][1]
        self.work_receipt.write_text("Worker inspected the packaged archive.\n", encoding="utf-8")
        self.proof = self.root / "proof.txt"
        self.proof.write_text("Independent functional recomputation fixture.\n", encoding="utf-8")
        self.spec["context"][0].update(status="FACT", observed_at="2026-12-04",
                                       sha256=json.loads(self.candidate.read_bytes())["archive"]["sha256"])

    receipt = native.TeamRuntimeTests.receipt
    rollouts = native.TeamRuntimeTests.rollouts
    register_route = native.TeamRuntimeTests.register_route

    def write_candidate(self):
        candidate = candidate_for(self.source)
        self.candidate.write_text(json.dumps(candidate, sort_keys=True, separators=(",", ":")) + "\n",
                                  encoding="ascii")

    def cli(self, *args, ok=True):
        result = subprocess.run(
            [sys.executable, "-B", str(native.TOOLS / "task_ledger.py"), "--store", str(self.store),
             "--project-root", str(self.root), *args],
            cwd=self.root.parent, text=True, capture_output=True, check=False,
        )
        self.assertEqual(0 if ok else 2, result.returncode, result.stderr or result.stdout)
        return result

    def started(self):
        spec = self.root / "contract.json"
        spec.write_text(json.dumps(self.spec), encoding="utf-8")
        self.id = json.loads(self.cli("create", "--spec", str(spec)).stdout)["task_id"]
        self.cli("start", self.id)
        self.cli("room-create", self.id, "--actor", "/root")

    def registered(self, actor, native_id, kind):
        _, route = self.register_route(self.receipt(actor, native_id, kind=kind), kind=kind)
        key = route["routing_id"]
        self.cli("room-register", self.id, "--actor", "/root", "--routing-id", key)
        return key

    def delegated(self):
        worker_route = self.registered("/root/maker", "native-maker", "worker")
        self.cli("delegate", self.id, "W1", "--actor", "/root", "--worker", "/root/maker",
                 "--ref", "native-maker", "--routing-id", worker_route)

    def independently_reviewed(self):
        self.delegated()
        self.cli("collect", self.id, "W1", "--file", str(self.candidate), "--file", str(self.work_receipt))
        verifier_route = self.registered("/root/verifier", "native-verifier", "verifier")
        self.cli("review", self.id, "W1", "--actor", "/root", "--reviewer", "/root/verifier",
                 "--routing-id", verifier_route, "--verdict", "PASS", "--level", "FUNCTIONALLY_VERIFIED",
                 "--evidence", str(self.proof))

    def verify(self):
        return self.cli("complete", self.id, "--actor", "/root")

    def run_check(self, *, ok=True):
        return self.cli("run-check", self.id, CHECK_ID, "--actor", "/root", ok=ok)

    def test_complete_collect_verify_deliver_and_duplicate_calls(self):
        self.started()
        self.run_check()
        self.run_check()
        self.independently_reviewed()
        self.assertEqual("VERIFIED", json.loads(self.verify().stdout)["state"])
        self.assertFalse(self.destination.exists())
        with ThreadPoolExecutor(max_workers=2) as pool:
            deliveries = list(pool.map(lambda _: self.cli("deliver", self.id, "--actor", "/root"), range(2)))
        self.assertEqual(deliveries[0].stdout, deliveries[1].stdout)
        self.assertEqual(self.candidate.read_bytes(), self.destination.read_bytes())
        audit = json.loads(self.cli("audit", self.id).stdout)
        actions = [event["action"] for event in audit["events"]]
        self.assertEqual("DELIVERED", audit["state"])
        self.assertEqual(1, actions.count("TRUST_CHECK_FINISHED"))
        self.assertEqual(1, actions.count("DELIVERED"))

    def test_incomplete_manifest_refused_then_corrected_in_same_attempt(self):
        self.started()
        self.delegated()
        failed = self.cli("collect", self.id, "W1", "--file", str(self.candidate), ok=False)
        self.assertIn("collection is missing declared deliverable", failed.stderr)
        self.assertEqual([], self.ledger.status(self.id)["work_packages"][0]["artifacts"])
        self.cli("collect", self.id, "W1", "--file", str(self.candidate), "--file", str(self.work_receipt))
        self.assertEqual("COLLECTED", self.ledger.status(self.id)["state"])

    def test_project_local_snapshot_rejects_link_and_outside_path(self):
        self.started()
        self.delegated()
        with tempfile.TemporaryDirectory(dir=self.root.parent) as other:
            external = self.root.parent / other / "external.txt"
            external.write_text("Out of scope.\n", encoding="utf-8")
            linked = self.root / "outside-link.txt"
            linked.symlink_to(external)
            for path, message in ((external, "project-local"), (linked, "cannot read")):
                with self.subTest(path=path):
                    failed = self.cli("collect", self.id, "W1", "--file", str(self.candidate),
                                      "--file", str(self.work_receipt), "--file", str(path), ok=False)
                    self.assertIn(message, failed.stderr)

    def test_machine_gate_cannot_be_skipped_or_self_reported(self):
        self.started()
        self.independently_reviewed()
        failed = self.cli("complete", self.id, "--actor", "/root", ok=False)
        self.assertIn("has no completed run", failed.stderr)
        wrong_id = self.cli("run-check", self.id, "other-check", "--actor", "/root", ok=False)
        self.assertIn("not registered", wrong_id.stderr)
        wrong_actor = self.cli("run-check", self.id, CHECK_ID, "--actor", "/root/maker", ok=False)
        self.assertIn("recorded orchestrator", wrong_actor.stderr)
        self.run_check()
        wrong_actor = self.cli("complete", self.id, "--actor", "/root/verifier", ok=False)
        self.assertIn("recorded orchestrator", wrong_actor.stderr)
        self.verify()

    def test_failed_check_preserved_then_repair_without_losing_attempt(self):
        self.started()
        self.candidate.write_text("{}\n", encoding="utf-8")
        failed = json.loads(self.run_check(ok=False).stdout)
        self.assertEqual("BLOCKED", failed["state"])
        self.assertIn("candidate differs", failed["reason"])
        self.cli("complete", self.id, "--actor", "/root", ok=False)
        self.write_candidate()
        self.cli("resume", self.id)
        self.run_check()
        attempts = [event["details"] for event in self.ledger.status(self.id)["events"]
                    if event["action"] == "TRUST_CHECK_FINISHED"]
        self.assertEqual(["FAIL", "PASS"], [attempt["status"] for attempt in attempts])
        self.assertNotEqual(attempts[0]["log"]["path"], attempts[1]["log"]["path"])
        for attempt in attempts:
            self.assertTrue((self.root / attempt["log"]["path"]).is_file())

    def test_missing_dependency_and_exhausted_check_budget(self):
        self.profile["budget"]["max_attempts"] = 1
        self.started()
        self.source.unlink()
        failed = json.loads(self.run_check(ok=False).stdout)
        self.assertIn("file is missing", failed["reason"])
        self.assertIn("budget exhausted", self.cli("resume", self.id, ok=False).stderr)

    def test_contract_rejects_downgrade_unsupported_risk_gate_and_source(self):
        def absent_profile(spec):
            del spec["trust"]

        def missing_candidate(spec):
            spec["work_packages"][0]["deliverables"] = [str(self.work_receipt.relative_to(self.root))]

        mutations = [
            (absent_profile, "require the registered trust profile"),
            (lambda spec: spec.update(trust={}), "full registered release-inventory profile"),
            (lambda spec: spec["trust"].update(required_checks=[]), "requires the registered"),
            (lambda spec: spec["trust"].update(risk="L2"), "only the L1"),
            (lambda spec: spec["trust"].update(delivery="external://destination"), "project-relative"),
            (lambda spec: spec.update(approval_gates=["change-runner"]), "authorization adapter"),
            (lambda spec: spec.update(context=[]), "versioned source FACT"),
            (missing_candidate, "declared as a work-package deliverable"),
        ]
        original = json.dumps(self.spec)
        for mutate, message in mutations:
            with self.subTest(message=message), self.assertRaisesRegex(GateError, message):
                draft = json.loads(original)
                mutate(draft)
                self.ledger.create(draft)

    def test_case_and_spelling_aliases_cannot_bypass_reserved_output_scope(self):
        del self.spec["trust"]
        work = self.spec["work_packages"][0]
        draft = self.root / "contract.json"
        cases = [
            ("ARTIFACTS/TRUST-PILOT/example.json", True, False),
            ("harness/Evidence/TRUST-PILOT/Candidates/example.json", True, True),
            ("artifacts/drafts/../Trust-Pilot/example.json", True, False),
            (str(self.root / "Artifacts/Trust-Pilot/example.json"), True, True),
            (f"../{self.root.name}/Artifacts/Trust-Pilot/example.json", True, False),
            ("other/artifacts/trust-pilot/example.json", False, False),
            ("artifacts/trust-pilot-notes/example.json", False, False),
            (str(self.root.parent / "another-project/artifacts/trust-pilot/example.json"), False, True),
        ]
        for declaration, reserved, in_brief in cases:
            with self.subTest(declaration=declaration, in_brief=in_brief):
                work["deliverables"] = ["ordinary.txt" if in_brief else declaration]
                work["brief_plan"]["outputs"] = [{
                    "artifact": declaration if in_brief else "ordinary.txt", "contents": "Manifest",
                }]
                draft.write_text(json.dumps(self.spec), encoding="utf-8")
                result = self.cli("create", "--spec", str(draft), ok=not reserved)
                if reserved:
                    self.assertIn("require the registered trust profile", result.stderr)
                else:
                    self.assertEqual("CREATED", json.loads(result.stdout)["state"])

    def test_input_distinct_from_contract_fact_blocks_even_for_matching_candidate(self):
        self.started()
        with ZipFile(self.source, "a") as archive:
            archive.writestr("release/second.txt", "A different release.")
        self.write_candidate()
        failed = json.loads(self.run_check(ok=False).stdout)
        self.assertIn("differs from the frozen release ZIP FACT", failed["reason"])

    def test_machine_log_drift_blocks_completed_verification(self):
        self.started()
        self.run_check()
        self.independently_reviewed()
        self.verify()
        task = self.ledger.status(self.id)
        result = next(event["details"] for event in task["events"] if event["action"] == "TRUST_CHECK_FINISHED")
        (self.root / result["log"]["path"]).write_text("replaced machine output\n", encoding="utf-8")
        audit = json.loads(self.cli("audit", self.id, ok=False).stdout)
        self.assertEqual("VERIFYING", audit["effective_state"])
        self.assertIn("log changed", audit["trust_issues"]["acceptance"])
        self.cli("deliver", self.id, "--actor", "/root", ok=False)
        self.assertFalse(self.destination.exists())

    def test_delivery_collision_unchanged_then_resume_and_detect_delivered_drift(self):
        self.started()
        self.run_check()
        self.independently_reviewed()
        self.verify()
        self.destination.parent.mkdir()
        self.destination.write_text("existing unrelated user file\n", encoding="utf-8")
        result = self.cli("deliver", self.id, "--actor", "/root", ok=False)
        self.assertEqual("BLOCKED", json.loads(result.stdout)["state"])
        self.assertEqual("existing unrelated user file\n", self.destination.read_text())
        self.destination.unlink()
        self.cli("resume", self.id)
        self.cli("deliver", self.id, "--actor", "/root")
        self.destination.write_text("changed delivered bytes\n", encoding="utf-8")
        audit = json.loads(self.cli("audit", self.id, ok=False).stdout)
        self.assertEqual("VERIFIED", audit["effective_state"])
        self.assertIn("delivered inventory changed", audit["trust_issues"]["delivery"])

    def test_check_timeout_and_cancellation_remain_blocked(self):
        self.started()
        for status in ("TIMEOUT", "CANCELLED"):
            with self.subTest(status=status), patch("trust_checks.run_check", return_value={
                "input": None, "artifact": None, "status": status, "exit_code": -9,
                "reason": "observed interruption", "stdout": "", "stderr": "",
            }):
                result = self.ledger.run_check(self.id, CHECK_ID, "/root")
                self.assertEqual("BLOCKED", result["state"])
                self.assertEqual(status, result["events"][-1]["details"]["status"])
                self.assertFalse(self.destination.exists())
            self.ledger.resume(self.id)
        self.run_check()


if __name__ == "__main__":
    unittest.main()
