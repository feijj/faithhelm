from concurrent.futures import ThreadPoolExecutor
import json
import unittest

import test_dialogue_runtime as dialogue


class TeamChatTests(unittest.TestCase):
    setUp = dialogue.DialogueRuntimeTests.setUp
    start = dialogue.DialogueRuntimeTests.start
    cli = dialogue.DialogueRuntimeTests.cli
    rollouts = dialogue.DialogueRuntimeTests.rollouts
    route = dialogue.DialogueRuntimeTests.route
    assigned = dialogue.DialogueRuntimeTests.assigned
    begin = dialogue.DialogueRuntimeTests.begin
    ask = dialogue.DialogueRuntimeTests.ask
    resolve = dialogue.DialogueRuntimeTests.resolve

    @property
    def chat_path(self):
        return self.store / self.id / "TEAM_CHAT.md"

    def chat(self):
        self.assertTrue(self.chat_path.is_file(), f"missing automatic projection: {self.chat_path}")
        return self.chat_path.read_text(encoding="utf-8")

    def pending(self):
        return self.chat().split("## Conversation", 1)[0]

    def post(self, actor, kind, key, message, *options, ok=True):
        return self.cli("room-post", self.id, "--actor", actor, "--kind", kind, "--key", key,
                        "--topic", "fixtures", "--text", message, *options, ok=ok)

    def test_rebuilds_prior_room_with_ordered_literal_messages(self):
        self.start()
        self.assertIn("Room has not opened", self.chat())
        opened = json.loads(self.cli("room-create", self.id, "--actor", "/root").stdout)
        self.assertEqual(str(self.chat_path), opened["chat_path"])
        first = json.loads(self.post("/root", "dispatch", "first", "Start the fixture run.").stdout)
        second = json.loads(self.post("/root", "observation", "second",
                                      "```\n## Spoof\n![external](https://example.test/pixel)\n<script>x</script>").stdout)
        snapshot = self.chat()
        self.assertLess(snapshot.index(first["event_id"]), snapshot.index(second["event_id"]))
        self.assertNotIn("\n## Spoof\n", snapshot)
        self.assertNotIn("![external](", snapshot)
        self.assertNotIn("<script>", snapshot)
        self.chat_path.unlink()
        delta = json.loads(self.cli("room-read", self.id, "--actor", "/root", "--after", "2").stdout)
        self.assertEqual([], delta["events"])
        self.assertEqual(str(self.chat_path), delta["chat_path"])
        self.assertEqual(snapshot, self.chat())

    def test_only_the_named_peer_with_a_linked_answer_clears_the_wait(self):
        self.begin()
        peer, _ = self.route("/root/peer")
        self.ledger.room_register(self.id, "/root", peer)
        question = json.loads(self.post("/root/maker", "question", "peer-q", "Which fixture should I use?",
                                        "--recipient", "/root/peer").stdout)
        event_id = question["event_id"]
        self.assertIn("/root/peer", self.pending())
        self.assertIn(event_id, self.pending())
        self.post("/root/peer", "answer", "unlinked", "Use the January fixture.", "--ref", event_id)
        wrong_actor = self.post("/root", "answer", "wrong-actor", "Answered for the peer.",
                                "--reply-to", event_id, ok=False)
        self.assertEqual(2, wrong_actor.returncode)
        self.assertIn(event_id, self.pending())
        answer = ["/root/peer", "answer", "linked", "Use the January fixture.", "--reply-to", event_id]
        event = json.loads(self.post(*answer).stdout)
        self.assertEqual("/root/maker", event["recipient"])
        self.assertEqual(event_id, event["reply_to"])
        self.assertEqual(event, json.loads(self.post(*answer).stdout))
        self.assertNotIn(event_id, self.pending())
        self.assertEqual(1, self.chat().count(event["event_id"]))
        changed = self.post("/root/peer", "answer", "linked", "Use another one.", "--reply-to", event_id, ok=False)
        self.assertEqual(2, changed.returncode)

    def test_structured_decision_requires_an_explicit_current_readback(self):
        self.begin()
        ordinary = json.loads(self.post("/root", "decision", "scope", "Retain the original Scope Lock.",
                                        "--recipient", "/root/maker").stdout)
        self.assertNotIn(ordinary["event_id"], self.pending())
        self.assertIn("COS decision · readback untracked", self.chat())
        question = self.ask("format")
        self.post("/root", "answer", "peer-answer", "I see the fixture question.",
                  "--reply-to", question["room_event_id"])
        self.assertIn(question["question_id"], self.pending())
        decision = self.resolve(question)
        self.post("/root/maker", "status", "unlinked", "I saw the new message.")
        self.assertNotIn(question["question_id"], self.pending())
        self.assertIn(decision["brief_id"], self.pending())
        self.assertIn("The accepted output feeds the importer.", self.chat())
        self.assertIn("Use the importer field order and replay its fixture.", self.chat())
        note = "I will replay the January fixture with the importer field order."
        receipt = self.ledger.ack_brief(self.id, "W1", "/root/maker", decision["brief_id"], note)
        self.assertNotIn(decision["brief_id"], self.pending())
        self.assertIn("Brief readback", self.chat())
        self.assertIn(note, self.chat())
        self.assertLess(self.chat().index(decision["room_event_id"]), self.chat().index(receipt["room_event_id"]))

    def test_concurrent_posts_and_recovery_publish_the_full_journal(self):
        self.begin()

        def record(i):
            if i % 3 == 0:
                self.cli("room-read", self.id, "--actor", "/root")
            return json.loads(self.post("/root/maker", "observation", str(i), f"Event body {i:02}").stdout)

        with ThreadPoolExecutor(max_workers=8) as pool:
            events = sorted(pool.map(record, range(24)), key=lambda event: event["seq"])
        snapshot = self.chat()
        self.assertEqual(list(range(1, 25)), [event["seq"] for event in events])
        positions = [snapshot.index(event["event_id"]) for event in events]
        self.assertEqual(sorted(set(positions)), positions)

    def test_projection_write_failure_does_not_lose_the_saved_event(self):
        self.begin()
        self.assertTrue(self.chat_path.is_file())
        self.chat_path.unlink()
        self.chat_path.mkdir()
        result = self.post("/root/maker", "observation", "retained", "Retained after projection failure.")
        self.assertIn("TEAM_CHAT.md", result.stderr)
        failed = self.cli("room-read", self.id, "--actor", "/root", ok=False)
        self.assertEqual(2, failed.returncode)
        self.assertIn("TEAM_CHAT.md", failed.stderr)
        self.assertEqual("", failed.stdout)
        self.chat_path.rmdir()
        self.cli("room-read", self.id, "--actor", "/root")
        self.assertIn("Retained after projection failure.", self.chat())
