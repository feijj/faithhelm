"""Synthetic Claude event fixtures exercising the shipped CLI, without native calls."""

import copy
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from uuid import uuid4


CLI = Path(__file__).resolve().parents[1] / "tools" / "task_ledger.py"
MODEL = "claude-sonnet-fixture"
ROOT_MODEL = "claude-opus-fixture"


class LedgerTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.store = self.root / "state"
        self.cos_id = str(uuid4())
        self.spec = {
            "team_protocol": "claude-code-v1",
            "orchestrator": "cos",
            "orchestrator_session_id": self.cos_id,
            "model_selection": {"orchestrator": ROOT_MODEL, "worker": MODEL},
            "objective": "Support a documented date format.",
            "original_request": "Accept documented slash dates.",
            "scope_lock": "Change the parser and synthetic inputs.",
            "acceptance_criteria": ["Check both supported date formats."],
            "approval_gates": [],
            "work_packages": [{
                "id": "W1",
                "goal": "Support documented slash dates.",
                "acceptance": ["Run both formats through the CLI."],
                "ownership": ["parser.py"],
                "deliverables": ["parser.py and work receipt"],
                "required_level": "FUNCTIONALLY_VERIFIED",
                "brief_plan": {
                    "use": "Read the date format through the existing CLI.",
                    "evidence": [{"source": "format.md", "status": "fact", "claim": "A legacy format exists."}],
                    "rationale": ["Keep one stable input interface."],
                    "inputs": [{"ref": "format.md", "interface": "Date format."}],
                    "dependencies": [],
                    "tools": ["Python"],
                    "skills": [],
                    "method": ["Run the parser."],
                    "edge_cases": ["Ambiguous ordering."],
                    "outputs": [{"artifact": "parser.py", "contents": "Date normalization."}],
                    "checks": [{"command": "python3 parser.py", "expected": "Exit zero.", "evidence": "check.log"}],
                    "stop_when": ["Capture both results."],
                    "escalate_when": ["Formats conflict."],
                    "report": ["Record results in the room."],
                },
            }],
        }

    def cli(self, *args, fail=None, plain=False):
        result = subprocess.run(
            [sys.executable, "-B", str(CLI), "--store", str(self.store), *map(str, args)],
            cwd=self.root, text=True, capture_output=True, check=False,
        )
        if fail:
            self.assertEqual(result.returncode, 2, result.stderr or result.stdout)
            self.assertIn(fail, result.stderr + result.stdout)
            return result
        self.assertEqual(result.returncode, 0, result.stderr or result.stdout)
        return result.stdout if plain else json.loads(result.stdout)

    def write(self, name, content):
        file = self.root / name
        file.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")
        return file

    def observation(self, name, session, model=MODEL, marker=None, *, child=False, forged_prose=False):
        event = {
            "session_id": session,
            "type": "assistant",
            "parent_tool_use_id": "parent" if child else None,
            "message": {
                "id": f"msg_{uuid4().hex}",
                "model": model,
                "content": [{"type": "text", "text": marker or "Observed fixture reply."}],
            },
        }
        if forged_prose:
            del event["message"]["model"]
        source = self.write(f"{name}.jsonl", json.dumps(event) + "\n")
        args = ["--plan-id", marker.split()[-1]] if marker else []
        if child or forged_prose:
            self.cli("capture-observation", source, "--session-id", session, *args, fail="no matching")
            return
        observed = self.cli("capture-observation", source, "--session-id", session, *args)
        return self.write(f"{name}.json", observed)

    def start(self, spec=None):
        self.task = self.cli("create", "--spec", self.write("contract.json", spec or self.spec))["task_id"]
        self.cli("start", self.task)
        self.chat = Path(self.cli("room-create", self.task, "--actor", "cos")["chat_path"])
        self.cos_observation = self.observation("cos", self.cos_id, ROOT_MODEL)

    def test_exact_outgoing_cos_prompt_and_outcome_are_recoverable(self):
        self.start()
        recorder = CLI.with_name("room_prompt.py")
        if not recorder.is_file():
            project = self.root / "installed"
            project.mkdir()
            installer = CLI.parents[2] / "install.py"
            subprocess.run([sys.executable, "-B", str(installer), "--project", str(project)],
                           check=True, capture_output=True)
            recorder = project / "fei-harness/tools/room_prompt.py"

        raw = "  Synthetic café prompt.  \r\n\r\nSecond line.\n".encode("utf-8")
        source = self.root / "prompt.txt"
        source.write_bytes(raw)

        def journal(command, *args, actor="cos", expected=0):
            result = subprocess.run(
                [sys.executable, "-B", str(recorder), "--store", str(self.store),
                 command, self.task, "--actor", actor, "--key", "brief", *args],
                capture_output=True, check=False,
            )
            self.assertEqual(expected, result.returncode, result.stderr)
            return result.stdout

        preparation = ("--recipient", "worker-one", "--tool", "claude --resume", "--source", str(source))
        journal("prepare", *preparation, actor="worker-one", expected=2)
        prepared = json.loads(journal("prepare", *preparation))
        self.assertEqual(raw, json.loads(journal("payload"))["message"].encode("utf-8"))
        journal("outcome", "--state", "submitted", "--result", "Synthetic transport accepted the prompt.")
        journal("payload", expected=2)
        source.unlink()
        self.chat.unlink()
        self.assertEqual(raw, journal("payload", "--raw"))
        self.assertIn(prepared["event_id"], self.chat.read_text(encoding="utf-8"))

    def route(self, name, *, kind="worker", wp="W1", session=None, model=MODEL, defer=False, fail=None):
        plan = self.cli("dispatch-plan", self.task, wp, "--actor", "cos", "--kind", kind)
        session = session or str(uuid4())
        receipt = {"plan_id": plan["plan_id"], "actor": name, "native_id": session}
        if not defer:
            receipt.update(
                orchestrator_evidence=str(self.cos_observation),
                execution_evidence=str(self.observation(f"{name}-ready", session, model,
                                                        f"FEI-ROUTE {plan['plan_id']}")),
            )
        args = ("routing-receipt", self.task, wp, "--actor", "cos", "--kind", kind, "--receipt",
                self.write(f"{name}-route.json", receipt))
        result = self.cli(*args, fail=fail)
        return session, result if fail else result["routing_id"], receipt, plan

    def delegate(self, name="worker", wp="W1"):
        session, route, receipt, plan = self.route(name, wp=wp)
        self.cli("room-register", self.task, "--actor", "cos", "--routing-id", route)
        self.cli("delegate", self.task, wp, "--actor", "cos", "--worker", name, "--ref", session,
                 "--routing-id", route)
        return session, receipt, plan

    def brief_id(self, wp="W1"):
        output = self.cli("brief", self.task, wp, plain=True)
        return re.search(r"Brief ID (BRIEF-[a-f0-9]+)", output)[1]

    def collect(self, session, *, file=None, execution=None, brief=None, wp="W1", fail=None):
        file = file or self.write("parser.py", "Collected worker artifact")
        execution = execution or self.observation(f"worker-executed-{wp}-{uuid4().hex}", session)
        self.cli("collect", self.task, wp, "--brief-id", brief or self.brief_id(wp),
                 "--execution-evidence", execution, "--file", file, fail=fail)
        return file

    def review(self, name="verifier", *, evidence=None, verdict="PASS", fail=None):
        session, route, receipt, plan = self.route(name, kind="verifier")
        self.cli("room-register", self.task, "--actor", "cos", "--routing-id", route)
        proof = evidence or self.write(f"{name}.log", f"{name}: independently drove the synthetic CLI.")
        execution = self.observation(f"{name}-executed", session)
        self.cli("review", self.task, "W1", "--actor", "cos", "--reviewer", name, "--routing-id", route,
                 "--brief-id", self.brief_id(), "--execution-evidence", execution,
                 "--verdict", verdict, "--level", "FUNCTIONALLY_VERIFIED", "--evidence", proof, fail=fail)
        return proof, receipt, plan

    def test_lifecycle_and_changed_review_evidence(self):
        self.start()
        worker, _, _ = self.delegate()
        artifact = self.collect(worker)
        proof, _, plan = self.review()
        self.assertIn("collection_sha256", plan)
        self.assertEqual(self.cli("complete", self.task)["state"], "COMPLETED")
        self.assertIn("COMPLETED", self.chat.read_text())
        proof.write_text("Changed evidence")
        self.cli("audit", self.task, fail="evidence")
        self.assertEqual(self.cli("reopen", self.task, "--reason", "Proof changed")["state"], "COLLECTED")
        self.review("verifier2")
        self.assertEqual(self.cli("complete", self.task)["state"], "COMPLETED")
        artifact.unlink()
        self.assertEqual(self.cli("status", self.task)["stale_packages"], {"W1": "artifact"})

    def test_channels_and_revision_require_acknowledgement(self):
        self.start()
        worker, _, _ = self.delegate()
        initial = self.brief_id()
        message = self.cli("room-post", self.task, "--actor", "worker", "--recipient", "cos",
                           "--key", "one", "--kind", "question", "--topic", "Input", "--text", "Which export?")
        repeated = self.cli("room-post", self.task, "--actor", "worker", "--recipient", "cos",
                            "--key", "one", "--kind", "question", "--topic", "Input", "--text", "Which export?")
        self.assertEqual(message["event_id"], repeated["event_id"])
        self.assertIn("owes a linked reply", self.chat.read_text())
        answer = self.cli("room-post", self.task, "--actor", "cos", "--key", "answer", "--kind", "answer",
                          "--topic", "Input", "--text", "Use the documented fixture.", "--reply-to", message["event_id"])
        self.assertEqual(answer["recipient"], "worker")
        self.assertNotIn("owes a linked reply", self.chat.read_text())
        question = self.cli("question", self.task, "W1", "--actor", "worker", "--key", "slug",
                            "--payload", self.write("question.json", {
                                "question": "Which order governs?", "blocking": True,
                                "evidence": [{"status": "fact", "source": "format.md", "claim": "Formats differ."}],
                                "options": [{"id": "guide", "approach": "Apply current guide", "tradeoff": "Bound scope."}],
                                "impact": "Ordering changes results.",
                            }))
        self.collect(worker, fail="blocking question")
        choice = {"selected_option": "guide", "answer": "Use the current guide.",
                  "rationale": "Versioned evidence.", "scope": "within_scope",
                  "instructions": [{"kind": "method", "text": "Use month first."}]}
        self.cli("resolve-question", self.task, "W1", "--actor", "cos", "--question-id", question["question_id"],
                 "--brief-id", initial, "--payload", self.write("choice.json", {**choice, "scope": "expand"}),
                 fail="linked contract")
        revision = self.cli("resolve-question", self.task, "W1", "--actor", "cos",
                            "--question-id", question["question_id"], "--brief-id", initial,
                            "--payload", self.write("choice.json", choice))
        self.collect(worker, brief=initial, fail="obsolete brief")
        self.collect(worker, fail="acknowledgement")
        self.cli("ack-brief", self.task, "W1", "--actor", "worker", "--brief-id", revision["brief_id"],
                 "--note", "Use month first in the documented fixture.")
        self.assertIn("Brief readback", self.chat.read_text())
        self.chat.unlink()
        self.cli("room-read", self.task, "--actor", "worker", "--after", answer["seq"])
        self.assertIn("Brief readback", self.chat.read_text())
        self.collect(worker)

    def test_observation_instead_of_actor_or_model_declaration(self):
        self.start()
        session, _, _, _ = self.route("unknown", defer=True)
        self.observation("child", session, child=True)
        self.observation("forged", session, forged_prose=True)
        self.route("wrong-model", model="claude-haiku-fixture", fail="observed worker model")
        worker, receipt, _ = self.delegate()
        self.collect(worker, execution=receipt["execution_evidence"], fail="resumed execution")
        stranger = self.observation("stranger", str(uuid4()))
        self.collect(worker, execution=stranger, fail="match the registered session")
        wrong = self.observation("wrong-resume", worker, "claude-haiku-fixture")
        self.collect(worker, execution=wrong, fail="match the registered session")
        self.collect(worker)

    def test_review_independence_and_failed_attempt_recovery(self):
        self.start()
        worker, _, _ = self.delegate()
        artifact = self.collect(worker)
        self.route("other-name", kind="verifier", session=worker, fail="another actor")
        self.review("copy-proof", evidence=artifact, fail="differ from contributing artifacts")
        self.review("first-review", verdict="FAIL")
        self.assertEqual(self.cli("status", self.task)["state"], "BLOCKED")
        self.assertEqual(self.cli("retry", self.task, "W1")["state"], "RUNNING")
        new_worker, _, plan = self.delegate("worker2")
        self.assertEqual(plan["attempt"], 2)
        self.collect(new_worker)
        self.review("next-review")
        self.assertEqual(self.cli("complete", self.task)["state"], "COMPLETED")
        reviewed = [e["details"]["verdict"] for e in self.cli("audit", self.task)["events"]
                    if e["action"] == "REVIEWED"]
        self.assertEqual(reviewed, ["FAIL", "PASS"])

    def test_contract_tampering_is_rejected(self):
        self.start()
        state_file = self.store / f"{self.task}.json"
        stored = json.loads(state_file.read_text())
        stored["contract"]["scope_lock"] = "Unauthorized change."
        state_file.write_text(json.dumps(stored))
        self.cli("status", self.task, fail="contract changed outside ledger")

    def test_dependency_revision_propagates_before_dependent_collection(self):
        self.spec["work_packages"].append(copy.deepcopy(self.spec["work_packages"][0]))
        second = self.spec["work_packages"][1]
        second["id"] = "W2"
        second["brief_plan"]["dependencies"] = [{"package": "W1", "requires": "Parser output."}]
        self.start()
        self.cli("dispatch-plan", self.task, "W2", "--actor", "cos", fail="dependency W1")
        worker, _, _ = self.delegate()
        self.collect(worker)
        before = self.brief_id("W2")
        self.cli("dispatch-plan", self.task, "W2", "--actor", "cos")
        question = self.cli("question", self.task, "W1", "--actor", "cos", "--key", "check",
                            "--payload", self.write("recheck.json", {
                                "question": "Which proof governs?", "blocking": True,
                                "evidence": [{"status": "fact", "source": "format.md", "claim": "Use current guide."}],
                                "options": [{"id": "current", "approach": "Check again", "tradeoff": "Rework."}],
                                "impact": "Dependent review uses freshness.",
                            }))
        revision = self.cli("resolve-question", self.task, "W1", "--actor", "cos",
                            "--question-id", question["question_id"], "--brief-id", self.brief_id(),
                            "--payload", self.write("resolve.json", {
                                "selected_option": "current", "answer": "Recheck.", "rationale": "Current output.",
                                "scope": "within_scope", "instructions": [{"kind": "evidence", "text": "Run the check."}],
                            }))
        self.assertEqual(revision["affected_packages"], ["W1", "W2"])
        self.assertNotEqual(self.brief_id("W2"), before)
        self.cli("dispatch-plan", self.task, "W2", "--actor", "cos", fail="obsolete brief")


    def test_changed_upstream_collection_requires_fresh_dependent_work(self):
        self.spec["work_packages"].append(copy.deepcopy(self.spec["work_packages"][0]))
        second = self.spec["work_packages"][1]
        second["id"] = "W2"
        second["brief_plan"]["dependencies"] = [{"package": "W1", "requires": "Parser output."}]
        self.start()
        worker, _, _ = self.delegate()
        original = self.collect(worker)
        dependent, _, _ = self.delegate("dependent", wp="W2")
        self.collect(dependent, file=self.write("dependent.py", "Consumed first parser."), wp="W2")

        original.write_text("Changed upstream parser")
        self.cli("retry", self.task, "W1")
        self.collect(worker, file=original)
        self.assertEqual(self.cli("status", self.task)["stale_packages"], {"W2": "dependency"})
        self.cli("dispatch-plan", self.task, "W2", "--actor", "cos", "--kind", "verifier",
                 fail="dependency")
        self.cli("retry", self.task, "W2")
        self.collect(dependent, file=self.write("dependent.py", "Consumed current parser."), wp="W2")
        self.assertEqual(self.cli("status", self.task)["stale_packages"], {})

    def test_missing_route_can_gain_evidence_and_mutation_requires_new_session(self):
        self.start()
        worker, route, receipt, plan = self.route("worker", defer=True)
        self.cli("room-register", self.task, "--actor", "cos", "--routing-id", route,
                 fail="verified and current")
        readiness = self.observation("readiness", worker, marker=f"FEI-ROUTE {plan['plan_id']}")
        receipt.update(orchestrator_evidence=str(self.cos_observation), execution_evidence=str(readiness))
        record = self.cli("routing-receipt", self.task, "W1", "--actor", "cos", "--receipt",
                          self.write("worker-route.json", receipt))
        self.assertEqual(record["routing_id"], route)
        self.assertEqual(record["status"], "VERIFIED")
        self.cli("room-register", self.task, "--actor", "cos", "--routing-id", route)
        self.cli("delegate", self.task, "W1", "--actor", "cos", "--worker", "worker", "--ref", worker,
                 "--routing-id", route)
        readiness.unlink()
        self.assertEqual(self.cli("status", self.task)["stale_packages"], {"W1": "worker-routing"})
        self.collect(worker, fail="worker routing evidence has changed")
        self.cli("retry", self.task, "W1")
        refreshed, _, _ = self.delegate("worker2")
        self.collect(refreshed)


if __name__ == "__main__":
    unittest.main()
