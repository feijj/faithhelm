import copy
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

TOOLS = Path(__file__).resolve().parents[1] / "tools"
sys.path.insert(0, str(TOOLS))
from task_ledger import GateError, Ledger


PLAN = {
    "use": "Rebuild the reconciliation report that operators import on Monday.",
    "evidence": [
        {"status": "fact", "source": "fixtures/jan.json:4", "claim": "Opening balance is 42."},
        {"status": "hypothesis", "source": "review note, section 3", "claim": "The dedup key may be nullable."},
    ],
    "rationale": ["Keep decimal precision because the importer compares exact values."],
    "inputs": [{"ref": "fixtures/jan.json", "interface": "JSON array of decimal strings"}],
    "tools": ["python3 -B"],
    "skills": [{"name": "test-driven-development", "path": ".agents/skills/test-driven-development/SKILL.md",
                "use": "Reproduce the null-key failure before changing code."}],
    "dependencies": [],
    "method": ["Capture baseline.", "Check original line IDs after repair."],
    "edge_cases": ["Two duplicate rows with a null key."],
    "outputs": [{"artifact": "jan-result.json", "contents": "JSON in the importer schema."}],
    "checks": [{"command": "python3 -B reconcile.py fixtures/jan.json", "expected": "exit 0 with balance 42",
                "evidence": "jan-check.log"}],
    "stop_when": ["Exit if fixture schema changes during replay."],
    "escalate_when": ["Ask COS if any transferred amount appears without a source ID."],
    "report": ["Return file paths, exact runtime commands and unresolved discrepancies."],
}
CONTRACT = {
    "objective": "Repair the report.",
    "original_request": "重建一月报表。 ",
    "scope_lock": "Reconciliation project only.",
    "orchestrator": "/root",
    "team_protocol": 2,
    "acceptance_criteria": ["Read the actual report."],
    "work_packages": [{
        "id": "W1",
        "goal": "Generate a compatible file.",
        "ownership": ["reconcile.py"],
        "deliverables": ["jan-result.json"],
        "acceptance": ["Importer sees balance 42."],
        "required_level": "FUNCTIONALLY_VERIFIED",
        "brief_plan": PLAN,
    }],
}


class TeamRuntimeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = self.root / "store"
        self.ledger = Ledger(self.store)
        self.catalog = self.root / "models_cache.json"
        self.catalog.write_text(json.dumps({"models": [
            {"slug": "gpt-6-astra", "visibility": "list"},
            {"slug": "gpt-6.1-sol", "visibility": "list"},
        ]}), encoding="utf-8")
        env_patch = patch.dict(os.environ, CODEX_HOME=str(self.root))
        env_patch.start()
        self.addCleanup(env_patch.stop)

    def start(self, spec=CONTRACT):
        task = self.ledger.create(spec)
        self.id = task["id"]
        self.ledger.start(self.id)
        return task

    def cli(self, *args, ok=True):
        result = subprocess.run(
            [sys.executable, "-B", str(TOOLS / "task_ledger.py"), "--store", str(self.store), *args],
            text=True, capture_output=True, check=False,
        )
        if ok:
            self.assertEqual(0, result.returncode, result.stderr)
        return result

    def receipt(self, actor, native_id, kind="worker", selection="gpt-6.1-sol", native_role="worker"):
        plan = json.loads(self.cli("dispatch-plan", self.id, "W1", "--actor", "/root",
                                   "--kind", kind, "--native-role", native_role).stdout)
        self.assertEqual(
            {"agent_type": native_role, "model": "gpt-6.1-sol", "fork_turns": "none", "reasoning_effort": "high"},
            plan["invocation"],
        )
        self.assertEqual("gpt-6-astra", plan["orchestrator_model"])
        self.assertEqual("execution_worker" if kind == "worker" else "independent_verifier", plan["role"])
        self.rollouts(actor, native_id, plan["invocation"], selection or "gpt-6.1-sol")
        root = self.root / f"{native_id}-root.jsonl"
        child = self.root / f"{native_id}-child.jsonl"
        receipt = {
            "plan_id": plan["plan_id"], "actor": actor, "native_id": native_id,
            "native_source": f"{root}:3",
            "invocation": plan["invocation"],
            "configuration": {"model": "gpt-6.1-sol", "source": "fixture/role.toml:2"},
            "orchestrator_selection": {"model": "gpt-6-astra", "source": f"{root}:2"},
        }
        if selection:
            receipt["selection"] = {"model": selection, "source": f"{child}:5"}
        return receipt

    def rollouts(self, actor, native_id, invocation, selection, root_model="gpt-6-astra"):
        def row(kind, **payload):
            return {"type": kind, "payload": payload}
        child_start = row("event_msg", type="task_started", turn_id="child-turn", root_turn_id="root-turn")
        parent_context = row("turn_context", turn_id="root-turn", root_turn_id="root-turn", model=root_model)
        root = [
            row("session_meta", id="native-root"), parent_context,
            row("response_item", type="function_call", call_id="native-call", name="spawn_agent",
                namespace="collaboration", arguments=json.dumps({**invocation, "task_name": actor.split("/")[-1]})),
            row("event_msg", type="item_completed", turn_id="root-turn",
                item={"type": "SubAgentActivity", "kind": "started", "id": "native-call",
                      "agent_path": actor, "agent_thread_id": native_id}),
        ]
        child = [
            row("session_meta", id=native_id, parent_thread_id="native-root", agent_path=actor),
            row("event_msg", type="task_started", turn_id="root-turn", root_turn_id="root-turn"),
            parent_context, child_start,
            row("turn_context", turn_id="child-turn", root_turn_id="root-turn", model=selection, effort="high"),
        ]
        for name, rows in (("root", root), ("child", child)):
            path = self.root / f"{native_id}-{name}.jsonl"
            path.write_text("".join(json.dumps(record) + "\n" for record in rows), encoding="utf-8")

    def register_route(self, receipt, kind="worker", ok=True, native_role="worker"):
        path = self.root / "receipt.json"
        path.write_text(json.dumps(receipt), encoding="utf-8")
        result = self.cli("routing-receipt", self.id, "W1", "--actor", "/root", "--kind", kind,
                          "--native-role", native_role, "--receipt", str(path), ok=ok)
        return result, json.loads(result.stdout) if result.stdout else {}

    def test_brief_renders_evidence_bound_actions_and_rejects_unlabeled_assertion(self):
        self.start()
        brief = self.cli("brief", self.id, "W1").stdout
        for value in ("重建一月报表。 ", "fixtures/jan.json:4", "fact", "hypothesis", "review note, section 3",
                      "Capture baseline.", "Check original line IDs after repair.", "balance 42", "jan-check.log",
                      "Exit if fixture schema changes", "Ask COS", "reconciliation report", "test-driven-development"):
            self.assertIn(value, brief)
        self.assertLess(brief.index("Capture baseline."), brief.index("Check original line IDs after repair."))
        changed = copy.deepcopy(CONTRACT)
        del changed["work_packages"][0]["brief_plan"]["evidence"][1]["source"]
        with self.assertRaisesRegex(GateError, "evidence"):
            self.ledger.create(changed)

    def test_receipt_distinguishes_request_configuration_and_selected_model(self):
        self.start()
        unknown = self.receipt("/root/sol", "native-sol", selection=None)
        _, recorded = self.register_route(unknown)
        self.assertEqual("UNKNOWN", recorded["status"])
        route_id = recorded["routing_id"]
        with self.assertRaisesRegex(GateError, "routing"):
            self.ledger.delegate(self.id, "W1", "/root/sol", "native-sol", actor="/root", routing_id=route_id)
        wrong = self.receipt("/root/wrong", "native-wrong", selection="gpt-6-astra")
        failure, mismatch = self.register_route(wrong, ok=False)
        self.assertEqual(2, failure.returncode)
        self.assertEqual("MISMATCH", mismatch["status"])
        with self.assertRaisesRegex(GateError, "routing"):
            self.ledger.delegate(self.id, "W1", "/root/wrong", "native-wrong", actor="/root",
                                 routing_id=mismatch["routing_id"])
        unknown["selection"] = {"model": "gpt-6.1-sol", "source": f"{self.root}/native-sol-child.jsonl:5"}
        _, verified = self.register_route(unknown)
        self.assertEqual("VERIFIED", verified["status"])
        self.assertEqual(route_id, verified["routing_id"])
        with self.assertRaisesRegex(GateError, "routing"):
            self.ledger.delegate(self.id, "W1", "/root/sol", "other-native-id", actor="/root", routing_id=route_id)
        self.ledger.delegate(self.id, "W1", "/root/sol", "native-sol", actor="/root", routing_id=route_id)

    def test_catalog_selects_future_visible_releases_and_preserves_plan_across_upgrade(self):
        spec_file = self.root / "contract.json"
        spec_file.write_text(json.dumps(CONTRACT), encoding="utf-8")
        created = json.loads(self.cli("create", "--spec", str(spec_file)).stdout)
        self.id = created["task_id"]
        self.cli("start", self.id)
        old = self.receipt("/root/original", "native-original")
        models = [("gpt-6.9-astra", "list"), ("gpt-6.10-astra", "list"), ("gpt-99-astra", "hide"),
                  ("gpt-7.2-sol", "list"), ("gpt-7.10-sol", "list"), ("gpt-99-sol-test", "list"),
                  ("gpt-100-terra", "list"), ("gpt-100-sol", None)]
        self.catalog.write_text(json.dumps({"models": [
            {"slug": slug, "visibility": visibility} for slug, visibility in models
        ]}), encoding="utf-8")
        newer = self.ledger.create(CONTRACT)
        self.assertEqual({"astra": "gpt-6.10-astra", "sol": "gpt-7.10-sol"}, newer["model_selection"])
        self.ledger.start(newer["id"])
        plan = self.ledger.dispatch_plan(newer["id"], "W1", "/root")
        self.assertEqual("gpt-6.10-astra", plan["orchestrator_model"])
        self.assertEqual("gpt-7.10-sol", plan["invocation"]["model"])
        self.assertIn("Requested model gpt-7.10-sol", plan["brief"])

        old_plan = self.ledger.dispatch_plan(self.id, "W1", "/root")
        self.assertEqual(old["plan_id"], old_plan["plan_id"])
        _, route = self.register_route(old)
        self.assertEqual("VERIFIED", route["status"])
        self.catalog.unlink()
        _, again = self.register_route(old)
        self.assertEqual(route, again)
        self.ledger.delegate(self.id, "W1", "/root/original", "native-original", actor="/root",
                             routing_id=route["routing_id"])

    def test_create_fails_closed_with_missing_family_or_explicit_wrong_family(self):
        spec = copy.deepcopy(CONTRACT)
        spec["work_packages"][0]["model"] = "gpt-6-astra"
        with self.assertRaisesRegex(GateError, "Sol"):
            self.ledger.create(spec)
        spec_file = self.root / "contract.json"
        spec_file.write_text(json.dumps(CONTRACT), encoding="utf-8")
        for visible, hidden, missing in (("astra", "sol", "Sol"), ("sol", "astra", "Astra")):
            with self.subTest(missing=missing):
                self.catalog.write_text(json.dumps({"models": [
                    {"slug": f"gpt-6-{visible}", "visibility": "list"},
                    {"slug": f"gpt-7-{hidden}", "visibility": "hide"},
                ]}), encoding="utf-8")
                failed = self.cli("create", "--spec", str(spec_file), ok=False)
                self.assertEqual(2, failed.returncode)
                self.assertIn(f"visible {missing}", failed.stderr)
        self.assertEqual([], self.ledger.list_tasks())

    def test_receipt_rejects_older_release_in_same_family(self):
        self.start()
        receipt = self.receipt("/root/older", "native-older", selection="gpt-6-sol")
        rejected, record = self.register_route(receipt, ok=False)
        self.assertEqual(2, rejected.returncode)
        self.assertEqual("MISMATCH", record["status"])
        self.assertIn("planned Sol model gpt-6.1-sol", record["reasons"][0])

    def test_legacy_receipt_recovers_exact_history_without_catalog_or_ledger_write(self):
        spec = copy.deepcopy(CONTRACT)
        spec["work_packages"][0]["model"] = "gpt-6.1-sol"
        self.start(spec)
        _, route = self.register_route(self.receipt("/root/historic", "native-historic"))
        path = self.store / f"{self.id}.json"
        legacy = json.loads(path.read_text(encoding="utf-8"))
        legacy.pop("model_selection")
        path.write_text(json.dumps(legacy), encoding="utf-8")
        self.catalog.unlink()
        saved = path.read_bytes()
        self.assertEqual(spec, self.ledger.status(self.id)["contract"])
        self.assertEqual(route["plan"]["plan_id"], self.ledger.dispatch_plan(self.id, "W1", "/root")["plan_id"])
        _, again = self.register_route(route["receipt"])
        self.assertEqual(route, again)
        self.assertEqual(saved, path.read_bytes())

    def test_unrouted_legacy_task_uses_live_pair_and_keeps_first_receipt_pair(self):
        self.start()
        path = self.store / f"{self.id}.json"
        legacy = json.loads(path.read_text(encoding="utf-8"))
        legacy.pop("model_selection")
        path.write_text(json.dumps(legacy), encoding="utf-8")
        _, route = self.register_route(self.receipt("/root/bootstrap", "native-bootstrap"))
        self.catalog.unlink()
        self.assertEqual(route["plan"]["plan_id"], self.ledger.dispatch_plan(self.id, "W1", "/root")["plan_id"])

    def test_receipt_rejects_fork_mismatch_and_root_model_mismatch(self):
        self.start()
        receipt = self.receipt("/root/sol", "native-sol")
        receipt["invocation"]["fork_turns"] = "all"
        failed, _ = self.register_route(receipt, ok=False)
        self.assertEqual(2, failed.returncode)
        self.assertIn("invocation", failed.stderr)
        receipt["invocation"]["fork_turns"] = "none"
        receipt["orchestrator_selection"]["model"] = "gpt-6.1-sol"
        self.rollouts("/root/sol", "native-sol", receipt["invocation"], "gpt-6.1-sol", root_model="gpt-6.1-sol")
        failed, recorded = self.register_route(receipt, ok=False)
        self.assertEqual(2, failed.returncode)
        self.assertEqual("MISMATCH", recorded["status"])
        self.assertEqual("RUNNING", self.ledger.status(self.id)["state"])

    def test_receipt_rejects_parent_context_copied_into_child_history_and_wrong_native_outcome(self):
        self.start()
        receipt = self.receipt("/root/sol", "native-sol")
        receipt["selection"] = {"model": "gpt-6-astra", "source": f"{self.root}/native-sol-child.jsonl:3"}
        rejected, _ = self.register_route(receipt, ok=False)
        self.assertEqual(2, rejected.returncode)
        self.assertIn("first own runtime turn", rejected.stderr)
        receipt["native_id"] = "stale-native-child"
        rejected, _ = self.register_route(receipt, ok=False)
        self.assertEqual(2, rejected.returncode)
        self.assertIn("native spawn outcome", rejected.stderr)

    def test_room_resumes_with_cursor_and_only_cos_controls_decisions(self):
        self.start()
        self.cli("room-create", self.id, "--actor", "/root")
        _, first = self.register_route(self.receipt("/root/sol", "native-sol"))
        _, second = self.register_route(self.receipt("/root/peer", "native-peer"))
        for route in (first, second):
            self.cli("room-register", self.id, "--actor", "/root", "--routing-id", route["routing_id"])
        base = ["room-post", self.id, "--actor", "/root/sol", "--topic", "W1-input",
                "--text", "Fixture B can be read", "--key", "task-1"]
        for kind in ("decision", "dispatch", "close"):
            self.assertEqual(2, self.cli(*base, "--kind", kind, ok=False).returncode)
        first_event = json.loads(self.cli(*base, "--kind", "observation", "--recipient", "/root",
                                         "--ref", "fixtures/b.json").stdout)
        self.assertEqual(first_event, json.loads(self.cli(*base, "--kind", "observation", "--recipient", "/root",
                                                         "--ref", "fixtures/b.json").stdout))
        self.assertEqual(2, self.cli(*base, "--kind", "observation", ok=False).returncode)
        next_event = json.loads(self.cli("room-post", self.id, "--actor", "/root", "--kind", "question",
                                        "--topic", "W1-input", "--text", "Which field?",
                                        "--key", "ask-1", "--recipient", "/root/sol").stdout)
        resumed = json.loads(self.cli("room-read", self.id, "--actor", "/root", "--after",
                                      str(first_event["seq"])).stdout)
        self.assertEqual([next_event], resumed["events"])
        self.assertEqual(next_event["seq"], resumed["cursor"])
        peer = json.loads(self.cli("room-read", self.id, "--actor", "/root/peer").stdout)
        self.assertEqual([first_event, next_event], peer["events"])
        self.assertEqual("RUNNING", self.ledger.status(self.id)["state"])
        with self.assertRaisesRegex(GateError, "independent verification"):
            self.ledger.complete(self.id)

    def test_room_concurrent_processes_write_each_event_once(self):
        self.start()
        self.cli("room-create", self.id, "--actor", "/root")
        def post(i):
            return json.loads(self.cli("room-post", self.id, "--actor", "/root", "--kind", "status",
                                       "--topic", "check", "--key", str(i), "--text", str(i)).stdout)
        with ThreadPoolExecutor(max_workers=8) as pool:
            events = list(pool.map(post, list(range(12)) * 2))
        self.assertEqual(events[:12], events[12:])
        read = json.loads(self.cli("room-read", self.id, "--actor", "/root").stdout)
        self.assertEqual(list(range(1, 13)), [event["seq"] for event in read["events"]])
        self.assertEqual(12, len({event["event_id"] for event in read["events"]}))

    def test_strict_verifier_route_keeps_independent_review_and_artifact_hash_gates(self):
        self.start()
        _, worker = self.register_route(self.receipt("/root/sol", "native-sol"))
        self.ledger.delegate(self.id, "W1", "/root/sol", "native-sol", actor="/root",
                             routing_id=worker["routing_id"])
        artifact = self.root / "jan-result.json"
        artifact.write_text("42")
        evidence = self.root / "review.log"
        evidence.write_text("Verified original opening balance")
        self.ledger.collect(self.id, "W1", artifact)
        native_role = "independent_verifier"
        _, verifier = self.register_route(self.receipt("/root/check", "native-check", kind="verifier",
                                                      native_role=native_role),
                                          kind="verifier", native_role=native_role)
        for actor, route in (("/root/sol", worker), ("/root/check", worker)):
            with self.assertRaises(GateError):
                self.ledger.review(self.id, "W1", actor, "PASS", evidence, "FUNCTIONALLY_VERIFIED", actor="/root",
                                   routing_id=route["routing_id"])
        self.ledger.review(self.id, "W1", "/root/check", "PASS", evidence, "FUNCTIONALLY_VERIFIED", actor="/root",
                           routing_id=verifier["routing_id"])
        artifact.write_text("43")
        with self.assertRaisesRegex(GateError, "changed"):
            self.ledger.complete(self.id)
        artifact.write_text("42")
        self.assertEqual("COMPLETED", self.ledger.complete(self.id)["state"])

    def test_review_retry_can_return_to_original_thread_with_current_route(self):
        self.start()
        owner = "/root/sol"
        native_id = "native-sol"
        receipt = self.receipt(owner, native_id)
        _, first = self.register_route(receipt)
        self.ledger.delegate(self.id, "W1", owner, native_id, actor="/root",
                             routing_id=first["routing_id"])
        artifact = self.root / "first.json"
        artifact.write_text("41")
        self.ledger.collect(self.id, "W1", artifact)
        evidence = self.root / "review.log"
        evidence.write_text("Expected 42, found 41.")
        _, verifier = self.register_route(self.receipt("/root/check", "native-check", kind="verifier"),
                                          kind="verifier")
        self.ledger.review(self.id, "W1", "/root/check", "FAIL", evidence, "FUNCTIONALLY_VERIFIED",
                           actor="/root", routing_id=verifier["routing_id"])
        retried = self.ledger.retry(self.id, "W1")
        package = retried["work_packages"][0]
        self.assertIsNone(package["worker"])
        self.assertFalse(package["artifacts"])
        history = [e["details"] for e in retried["events"] if e["action"] == "DELEGATED"]
        self.assertEqual((history[-1]["worker"], history[-1]["ref"]), (owner, native_id))
        with self.assertRaisesRegex(GateError, "attempt"):
            self.ledger.delegate(self.id, "W1", owner, native_id, actor="/root",
                                 routing_id=first["routing_id"])
        # Reuse the original identity and spawn evidence. No new thread is created.
        plan = self.ledger.dispatch_plan(self.id, "W1", "/root")
        self.assertEqual(plan["attempt"], 2)
        _, current = self.register_route(dict(receipt, plan_id=plan["plan_id"]))
        self.assertEqual(current["status"], "VERIFIED")
        self.assertNotEqual(current["routing_id"], first["routing_id"])
        assigned = self.ledger.delegate(self.id, "W1", owner, native_id, actor="/root",
                                        routing_id=current["routing_id"])["work_packages"][0]
        self.assertEqual((assigned["worker"], assigned["handoff_ref"], assigned["attempt"]),
                         (owner, native_id, 2))

    def test_dispatch_waits_for_current_dependency_and_rejects_dependency_cycles(self):
        spec = copy.deepcopy(CONTRACT)
        second = copy.deepcopy(spec["work_packages"][0])
        second["id"] = "W2"
        second["brief_plan"]["dependencies"] = [{"package": "W1", "requires": "Read prepared output"}]
        spec["work_packages"].append(second)
        self.start(spec)
        _, first = self.register_route(self.receipt("/root/sol", "native-sol"))
        self.ledger.delegate(self.id, "W1", "/root/sol", "native-sol", actor="/root",
                             routing_id=first["routing_id"])
        with self.assertRaisesRegex(GateError, "requires current collected"):
            self.ledger.dispatch_plan(self.id, "W2", "/root")
        artifact = self.root / "data.txt"
        artifact.write_text("prepared output")
        self.ledger.collect(self.id, "W1", artifact)
        self.assertIn("Read prepared output", self.ledger.dispatch_plan(self.id, "W2", "/root")["brief"])
        artifact.write_text("modified")
        with self.assertRaisesRegex(GateError, "requires current collected"):
            self.ledger.dispatch_plan(self.id, "W2", "/root")
        spec["work_packages"][0]["brief_plan"]["dependencies"] = [{"package": "W2", "requires": "cycle"}]
        with self.assertRaisesRegex(GateError, "cycle"):
            self.ledger.create(spec)

    def test_handoff_preserves_contributor_history_and_refuses_collection_boundary(self):
        old = copy.deepcopy(CONTRACT)
        del old["team_protocol"]
        del old["work_packages"][0]["brief_plan"]
        self.start(old)
        self.ledger.delegate(self.id, "W1", "researcher", "native-1")
        with self.assertRaisesRegex(GateError, "orchestrator"):
            self.ledger.handoff(self.id, "W1", "worker", "native-2", "researcher", "Finished research")
        self.ledger.handoff(self.id, "W1", "worker", "native-2", "/root", "Finished research")
        artifact = self.root / "output.txt"
        artifact.write_text("report")
        evidence = self.root / "review.txt"
        evidence.write_text("proof of report")
        self.ledger.collect(self.id, "W1", artifact)
        with self.assertRaisesRegex(GateError, "uncollected"):
            self.ledger.handoff(self.id, "W1", "worker2", "native-3", "/root", "too late")
        for actor in ("researcher", "worker"):
            with self.assertRaisesRegex(GateError, "contributing"):
                self.ledger.review(self.id, "W1", actor, "PASS", evidence, "FUNCTIONALLY_VERIFIED")
        self.ledger.review(self.id, "W1", "separate-verifier", "PASS", evidence, "FUNCTIONALLY_VERIFIED")
        self.assertEqual("COMPLETED", self.ledger.complete(self.id)["state"])
