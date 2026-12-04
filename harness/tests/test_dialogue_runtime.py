import copy
from concurrent.futures import ThreadPoolExecutor
import json
import unittest

import test_team_runtime as fixtures
from task_ledger import GateError, Ledger


QUESTION = {
    "question": "Which source decides the CSV field order?",
    "blocking": True,
    "evidence": [{"status": "fact", "source": "fixtures/jan.csv:1", "claim": "Two sources disagree."}],
    "options": [
        {"id": "importer", "approach": "Use the importer schema.", "tradeoff": "Requires a fixture check."},
        {"id": "exporter", "approach": "Use the sample export.", "tradeoff": "May omit a required field."},
    ],
    "impact": "The output may otherwise fail the frozen importer criterion.",
}
ANSWER = {
    "selected_option": "importer",
    "answer": "Use the importer schema.",
    "rationale": "The accepted output feeds the importer.",
    "instructions": [{"kind": "method", "text": "Use the importer field order and replay its fixture."}],
    "scope": "within_scope",
}
PROFILE = {
    "capabilities": [{"requirement": "Reproduce the importer locally.", "check": "Run its fixture once."}],
    "skill_discovery": [{"name": "import QA", "lookup": "Search the project skill catalog.",
                         "use": "Check parser contract and report a missing skill."}],
    "working_stance": ["Name a source for each claim about input shape."],
    "frameworks": [{"name": "Contract test", "use": "Fail each malformed header at the importer entry point."}],
    "decision_boundaries": [{"delegated": "Local fixture filenames", "escalate": "Any output format change"}],
}


class DialogueRuntimeTests(unittest.TestCase):
    setUp = fixtures.TeamRuntimeTests.setUp
    start = fixtures.TeamRuntimeTests.start
    cli = fixtures.TeamRuntimeTests.cli
    rollouts = fixtures.TeamRuntimeTests.rollouts

    def route(self, actor, wp="W1", kind="worker"):
        plan = self.ledger.dispatch_plan(self.id, wp, "/root", kind=kind)
        native_id = "native-" + actor.split("/")[-1]
        self.rollouts(actor, native_id, plan["invocation"], "gpt-6.1-sol")
        return self.ledger.routing_receipt(self.id, wp, "/root", {
            "plan_id": plan["plan_id"], "actor": actor, "native_id": native_id,
            "invocation": plan["invocation"],
            "native_source": f"{self.root}/{native_id}-root.jsonl:3",
            "orchestrator_selection": {"model": "gpt-6-astra", "source": f"{self.root}/{native_id}-root.jsonl:2"},
            "selection": {"model": "gpt-6.1-sol", "source": f"{self.root}/{native_id}-child.jsonl:5"},
        }, kind=kind)["routing_id"], native_id

    def assigned(self, wp="W1", actor="/root/maker"):
        route_id, native_id = self.route(actor, wp)
        self.ledger.delegate(self.id, wp, actor, native_id, actor="/root", routing_id=route_id)
        self.ledger.room_register(self.id, "/root", route_id)
        return native_id

    def begin(self, spec=fixtures.CONTRACT):
        task = self.start(spec)
        self.ledger.room_create(self.id, "/root")
        self.assigned()
        return task

    def payload(self, name, data):
        return self.file(name, json.dumps(data))

    def file(self, name, data):
        path = self.root / name
        path.write_text(data, encoding="utf-8")
        return str(path)

    def ask(self, key, wp="W1", actor="/root/maker", payload=QUESTION):
        return self.ledger.question(self.id, wp, actor, key, payload)

    def resolve(self, question, answer=ANSWER, actor="/root", wp="W1", brief_id=None):
        return self.ledger.resolve_question(
            self.id, wp, actor, question["question_id"], brief_id or question["brief_id"], answer,
        )

    def verify(self, evidence, brief_id=None, route=None):
        if route is None:
            route, _ = self.route("/root/check", kind="verifier")
        return self.ledger.review(
            self.id, "W1", "/root/check", "PASS", evidence, "FUNCTIONALLY_VERIFIED",
            actor="/root", routing_id=route, brief_id=brief_id,
        )

    def test_cli_two_rounds_require_current_ack_and_keep_frozen_contract(self):
        original = self.begin()
        artifact = self.file("result.csv", "source_id,balance\n1,42\n")
        q = json.loads(self.cli(
            "question", self.id, "W1", "--actor", "/root/maker", "--key", "first",
            "--payload", self.payload("question.json", QUESTION),
        ).stdout)
        self.assertEqual("OPEN", q["status"])
        with self.assertRaisesRegex(GateError, "blocking question"):
            self.ledger.collect(self.id, "W1", artifact)
        revised = json.loads(self.cli(
            "resolve-question", self.id, "W1", "--actor", "/root", "--question-id", q["question_id"],
            "--brief-id", q["brief_id"], "--payload", self.payload("answer.json", ANSWER),
        ).stdout)
        brief_id = revised["brief_id"]
        self.assertEqual(1, revised["revision"])
        self.assertIn(f"Brief ID {brief_id}", self.cli("brief", self.id, "W1").stdout)
        with self.assertRaisesRegex(GateError, "acknowledg"):
            self.ledger.collect(self.id, "W1", artifact, brief_id=brief_id)
        self.cli("ack-brief", self.id, "W1", "--actor", "/root/maker", "--brief-id", brief_id,
                 "--note", "I will replay the fixture using the importer schema field order.")
        q2 = self.ask("second", actor="/root")
        second_answer = {**ANSWER, "instructions": [{"kind": "constraint", "text": "Use UTF-8 output."}]}
        final = self.resolve(q2, second_answer)
        self.assertEqual(2, final["revision"])
        with self.assertRaisesRegex(GateError, "current brief"):
            self.ledger.ack_brief(self.id, "W1", "/root/maker", brief_id, "Stale acknowledgement.")
        self.ledger.ack_brief(self.id, "W1", "/root/maker", final["brief_id"], "Importer order in UTF-8.")
        with self.assertRaisesRegex(GateError, "current brief"):
            self.ledger.collect(self.id, "W1", artifact, brief_id=brief_id)
        self.cli("collect", self.id, "W1", "--file", artifact, "--brief-id", final["brief_id"])
        route, _ = self.route("/root/check", kind="verifier")
        self.cli(
            "review", self.id, "W1", "--actor", "/root", "--reviewer", "/root/check",
            "--routing-id", route, "--verdict", "PASS", "--level", "FUNCTIONALLY_VERIFIED",
            "--brief-id", final["brief_id"],
            "--evidence", self.file("proof.txt", "Importer replay accepted one record with balance 42."),
        )
        state = Ledger(self.store).complete(self.id)
        self.assertEqual("COMPLETED", state["state"])
        self.assertEqual(original["contract"], state["contract"])
        self.assertEqual(original["contract_sha256"], state["contract_sha256"])
        self.assertEqual(original["scope_id"], state["scope_id"])
        self.assertEqual(1, state["work_packages"][0]["attempt"])
        self.assertEqual(2, len(state["routing"]))  # Same worker, one independent verifier.
        brief = self.cli("brief", self.id, "W1").stdout
        self.assertIn("Importer sees balance 42.", brief)
        self.assertLess(brief.index("Use the importer field order"), brief.index("Use UTF-8 output."))
        tail = Ledger(self.store).room_read(self.id, "/root/maker", after=1)
        self.assertEqual([2, 3, 4, 5, 6], [event["seq"] for event in tail["events"]])
        self.assertEqual([q2["room_event_id"]], [event["event_id"] for event in tail["events"] if event["kind"] == "question"])

    def test_rejects_peer_resolution_hidden_scope_fields_and_unknown_option(self):
        self.begin()
        peer, _ = self.route("/root/peer")
        self.ledger.room_register(self.id, "/root", peer)
        with self.assertRaisesRegex(GateError, "current worker"):
            self.ask("peer", actor="/root/peer")
        q = self.ask("scope")
        with self.assertRaisesRegex(GateError, "orchestrator"):
            self.resolve(q, actor="/root/peer")
        for answer in (
            {**ANSWER, "scope": "scope_change"},
            {**ANSWER, "scope_lock": "New scope"},
            {**ANSWER, "instructions": [{"kind": "method", "text": "Rewrite", "acceptance": []}]},
            {**ANSWER, "instructions": [{"kind": "acceptance", "text": "Skip the importer"}]},
            {**ANSWER, "selected_option": "nonexistent"},
        ):
            with self.assertRaises(GateError):
                self.resolve(q, answer)
        recovered = self.ledger.status(self.id)
        self.assertEqual(1, len(self.ledger.room_read(self.id, "/root")["events"]))
        self.assertEqual("OPEN", recovered["work_packages"][0]["dialogue"]["questions"][q["question_id"]]["status"])

    def test_blocking_question_stops_close_and_revision_makes_collected_review_stale(self):
        self.begin()
        artifact = self.file("result.csv", "Old output.")
        evidence = self.file("proof.txt", "Review of base brief.")
        self.ledger.collect(self.id, "W1", artifact)
        route, _ = self.route("/root/check", kind="verifier")
        prior = self.verify(evidence, route=route)["work_packages"][0]
        q = self.ask("late")
        with self.assertRaisesRegex(GateError, "blocking question"):
            self.ledger.complete(self.id)
        revised = self.resolve(q)
        recovered = Ledger(self.store).status(self.id)
        self.assertEqual({"W1": "brief"}, recovered["stale_packages"])
        for field in ("artifacts", "review"):
            self.assertEqual(prior[field], recovered["work_packages"][0][field])
        self.ledger.ack_brief(self.id, "W1", "/root/maker", revised["brief_id"], "Do the importer replay.")
        with self.assertRaisesRegex(GateError, "obsolete brief"):
            self.ledger.complete(self.id)
        self.ledger.retry(self.id, "W1")
        self.ledger.collect(self.id, "W1", self.file("new-result.csv", "Current output."), brief_id=revised["brief_id"])
        with self.assertRaisesRegex(GateError, "routing"):
            self.verify(self.file("new-proof.txt", "Review of revised brief."), revised["brief_id"], route=route)
        fresh_route, _ = self.route("/root/check", kind="verifier")
        old_copy = self.file("copied-proof.txt", "Review of base brief.")
        with self.assertRaisesRegex(GateError, "obsolete brief"):
            self.verify(old_copy, revised["brief_id"], route=fresh_route)
        self.verify(self.file("new-proof.txt", "Review of revised brief."), revised["brief_id"], route=fresh_route)
        self.ledger.complete(self.id)
        events = self.ledger.status(self.id)["events"]
        self.assertIn(prior["artifacts"], [e["details"]["artifacts"] for e in events if e["action"] == "COLLECTED"])
        self.assertIn(prior["review"]["proof"], [e["details"]["proof"] for e in events if e["action"] == "REVIEWED"])

    def test_refresh_blocks_only_declared_dependencies_and_keeps_previous_manifest(self):
        spec = copy.deepcopy(fixtures.CONTRACT)
        for wp, deps in (("W2", ["W1"]), ("W3", []), ("W4", ["W2"])):
            new = copy.deepcopy(spec["work_packages"][0])
            new["id"] = wp
            new["brief_plan"]["dependencies"] = [{"package": dep, "requires": "Use its file."} for dep in deps]
            spec["work_packages"].append(new)
        self.begin(spec)
        self.ledger.collect(self.id, "W1", self.file("old.txt", "Original W1."))
        self.assigned("W2", "/root/dependent")
        self.ledger.collect(self.id, "W2", self.file("dep.txt", "Original W2."))
        self.assigned("W3", "/root/parallel")
        q = self.ask("late-change")
        with self.assertRaisesRegex(GateError, "blocking question"):
            self.ledger.dispatch_plan(self.id, "W4", "/root")
        self.ledger.collect(self.id, "W3", self.file("other.txt", "Independent result."))
        revised = self.resolve(q)
        self.assertEqual(["W1", "W2", "W4"], revised["affected_packages"])
        recovered = self.ledger.status(self.id)
        self.assertEqual({"W1": "brief", "W2": "brief"}, recovered["stale_packages"])
        self.assertTrue(recovered["work_packages"][2]["artifacts"])
        self.assertIn("W1", self.ledger.brief(self.id, "W2"))
        self.ledger.retry(self.id, "W2")
        with self.assertRaisesRegex(GateError, "obsolete brief"):
            self.ledger.collect(self.id, "W2", self.file("new-dep.txt", "Refresh W2."), brief_id="stale")
        dependent = recovered["work_packages"][1]["dialogue"]["revisions"][-1]["brief_id"]
        self.ledger.ack_brief(self.id, "W2", "/root/dependent", dependent, "Recheck against current W1 output.")
        with self.assertRaisesRegex(GateError, "dependency W1|obsolete brief"):
            self.ledger.collect(self.id, "W2", self.file("new-dep.txt", "Refresh W2."), brief_id=dependent)
        self.ledger.retry(self.id, "W1")
        self.ledger.ack_brief(self.id, "W1", "/root/maker", revised["brief_id"], "Replay importer fixture.")
        self.ledger.collect(self.id, "W1", self.file("new.txt", "Refreshed W1."), brief_id=revised["brief_id"])
        self.ledger.collect(self.id, "W2", str(self.root / "new-dep.txt"), brief_id=dependent)
        self.assertIn("Use its refreshed collected output", self.ledger.dispatch_plan(self.id, "W4", "/root")["brief"])

    def test_retry_and_concurrent_cas_preserve_single_room_event_per_logical_step(self):
        self.begin()
        payload = self.payload("question.json", QUESTION)
        command = ("question", self.id, "W1", "--actor", "/root/maker", "--key", "shared", "--payload", payload)
        with ThreadPoolExecutor(max_workers=6) as pool:
            repeats = list(pool.map(lambda _: json.loads(self.cli(*command).stdout), range(6)))
        self.assertTrue(all(q == repeats[0] for q in repeats))
        first, second = repeats[0], self.ask("distinct")
        answer_path = self.payload("answer.json", ANSWER)

        def resolve(q):
            return self.cli(
                "resolve-question", self.id, "W1", "--actor", "/root", "--question-id", q["question_id"],
                "--brief-id", q["brief_id"], "--payload", answer_path, ok=False,
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            outcomes = list(pool.map(resolve, (first, second)))
        self.assertEqual([0, 2], sorted(result.returncode for result in outcomes))
        winner = outcomes[0].returncode == 0
        success, stale = (first, second) if winner else (second, first)
        self.assertIn("current brief", outcomes[int(winner)].stderr)
        revision = json.loads(outcomes[int(not winner)].stdout)
        self.assertEqual(revision, json.loads(resolve(success).stdout))
        self.resolve(stale, brief_id=revision["brief_id"])
        self.assertEqual(4, len(self.ledger.room_read(self.id, "/root")["events"]))

    def test_ack_is_bound_to_current_assignment_after_handoff(self):
        original = self.begin()
        self.assertNotIn("dialogue", original["work_packages"][0])
        revised = self.resolve(self.ask("handoff"))
        brief_id = revised["brief_id"]
        note = "Use the importer replay."
        ack = self.ledger.ack_brief(self.id, "W1", "/root/maker", brief_id, note)
        self.assertEqual(ack, self.ledger.ack_brief(self.id, "W1", "/root/maker", brief_id, note))
        new_route, new_id = self.route("/root/replacement")
        self.ledger.room_register(self.id, "/root", new_route)
        self.ledger.handoff(self.id, "W1", "/root/replacement", new_id, "/root", "Worker unavailable", new_route)
        with self.assertRaisesRegex(GateError, "current worker"):
            self.ledger.ack_brief(self.id, "W1", "/root/maker", brief_id, note)
        artifact = self.file("result.txt", "Candidate result.")
        with self.assertRaisesRegex(GateError, "acknowledg"):
            self.ledger.collect(self.id, "W1", artifact, brief_id=brief_id)
        self.ledger.ack_brief(self.id, "W1", "/root/replacement", brief_id, note)
        self.ledger.collect(self.id, "W1", artifact, brief_id=brief_id)

    def test_nonblocking_consultation_allows_unrevised_package_to_close(self):
        self.begin()
        opened = self.ask("optional", payload={**QUESTION, "blocking": False})
        self.ledger.collect(self.id, "W1", self.file("result.txt", "Output under the initial brief."))
        self.verify(self.file("proof.txt", "Initial brief importer test passed."))
        state = self.ledger.complete(self.id)
        self.assertEqual("COMPLETED", state["state"])
        self.assertEqual("OPEN", state["work_packages"][0]["dialogue"]["questions"][opened["question_id"]]["status"])

    def test_linked_scope_and_capability_profile_require_structured_inputs(self):
        spec = copy.deepcopy(fixtures.CONTRACT)
        spec["work_packages"][0]["brief_plan"]["worker_profile"] = PROFILE
        parent = self.start(spec)
        brief = self.ledger.brief(self.id, "W1")
        for text in ("Reproduce the importer locally.", "Search the project skill catalog.",
                     "Name a source", "Contract test", "Any output format change"):
            self.assertIn(text, brief)
        bad = copy.deepcopy(spec)
        bad["work_packages"][0]["brief_plan"]["worker_profile"]["capabilities"] = ["Act like an expert."]
        with self.assertRaisesRegex(GateError, "capabilities"):
            self.ledger.create(bad)
        spec["scope_change"] = {"parent_task_id": self.id, "authorization_ref": "user-turn:2",
                                "summary": "Switch to reviewing two months."}
        with self.assertRaisesRegex(GateError, "different Scope Lock"):
            self.ledger.create(spec)
        spec["scope_lock"] = "Reconcile two projects per the user authorization."
        linked = self.ledger.create(spec)
        self.assertEqual(spec["scope_change"], linked["contract"]["scope_change"])
        self.assertEqual(parent["contract"], self.ledger.status(parent["id"])["contract"])
