from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import json
import subprocess
import sys
import unittest

import test_team_runtime as fixtures


class RoomPromptTests(unittest.TestCase):
    setUp = fixtures.TeamRuntimeTests.setUp
    start = fixtures.TeamRuntimeTests.start
    cli = fixtures.TeamRuntimeTests.cli

    def open_room(self):
        self.start()
        self.cli("room-create", self.id, "--actor", "/root")
        return self.store / self.id / "TEAM_CHAT.md"

    def prompt(self, command, *args, key="kickoff", actor="/root", expected=0):
        called = subprocess.run([
            sys.executable, "-B", str(fixtures.TOOLS / "room_prompt.py"), "--store", str(self.store),
            command, self.id, "--actor", actor, "--key", key, *args,
        ], capture_output=True, check=False)
        self.assertEqual(expected, called.returncode, called.stderr.decode("utf-8"))
        return called

    def prepare(self, source, *args, recipient="/root/new_worker", tool="spawn_agent", **kwargs):
        return self.prompt("prepare", "--tool", tool, "--recipient", recipient,
                           "--source", str(source), *args, **kwargs)

    def outcome(self, state, result, *args, **kwargs):
        return self.prompt("outcome", "--state", state, "--result", result, *args, **kwargs)

    def events(self):
        room = json.loads(self.cli("room-read", self.id, "--actor", "/root").stdout)
        return room["members"], room["events"]

    def test_exact_long_kickoff_is_recorded_before_native_payload_is_available(self):
        chat = self.open_room()
        source = self.root / "multiline.txt"
        first = "  茶灯 🔎 e\u0301\t  \r\n\r\n```\n## Heading & <script>\n![image](https://example.test/image)\n"
        raw = (first + "training fixture **literal**\n" * 12000 + "end prompt  \r\n\r\n").encode("utf-8")
        source.write_bytes(raw)
        self.assertIn(b"prepare", self.prompt("payload", expected=2).stderr)
        self.assertIn(b"orchestrator", self.prepare(source, actor="/root/new_worker", expected=2).stderr)
        prepared = json.loads(self.prepare(source).stdout)
        members, entries = self.events()
        self.assertEqual({"/root"}, members.keys())
        self.assertEqual(["/root/new_worker"], [entry["recipient"] for entry in entries])
        self.assertEqual(raw, entries[0]["text"].encode("utf-8"))
        self.assertEqual(prepared["event_id"], entries[0]["event_id"])
        snapshot = chat.read_bytes()
        self.assertIn(b"attempt 1 \xc2\xb7 prepared", snapshot)
        self.assertNotIn(b"submitted", snapshot)
        self.assertIn(f"UTF-8 bytes {len(raw)}".encode(), snapshot)
        self.assertIn(sha256(raw).hexdigest().encode(), snapshot)
        self.assertIn("  茶灯 🔎 e\u0301\t  ".encode(), snapshot)
        self.assertIn(b"> end prompt  \n", snapshot)
        self.assertNotIn(b"<script>", snapshot)
        self.assertEqual(12000, snapshot.count(b"> training fixture \\*\\*literal\\*\\*\n"))
        chat.unlink()
        source.unlink()
        retrieved = self.prompt("payload").stdout
        self.assertEqual(raw, json.loads(retrieved)["message"].encode("utf-8"))
        self.assertEqual(snapshot, chat.read_bytes())
        self.assertEqual(raw, self.prompt("payload", "--raw").stdout)

    def test_failure_and_retry_keep_stable_ids_and_only_observed_outcomes(self):
        chat = self.open_room()
        source = self.root / "prompt.txt"
        raw = b"Follow the current brief.  \n"
        source.write_bytes(raw)
        self.assertIn(b"prepared", self.outcome("submitted", "fixture acknowledgement", expected=2).stderr)
        with ThreadPoolExecutor(max_workers=4) as pool:
            duplicates = list(pool.map(lambda _: self.prepare(source).stdout, range(8)))
        self.assertEqual(1, len(set(duplicates)))
        self.assertEqual(1, len(self.events()[1]))
        self.assertIn(b"failed outcome", self.prepare(source, "--attempt", "2", expected=2).stderr)
        failed = self.outcome("failed", "Native fixture rejected the submission.").stdout
        self.assertEqual(failed, self.outcome("failed", "Native fixture rejected the submission.").stdout)
        self.assertIn(b"different event", self.outcome("submitted", "fixture acknowledgement", expected=2).stderr)
        self.assertIn(b"already has an outcome", self.prompt("payload", expected=2).stderr)
        source.write_bytes(raw + b"Changed prompt.")
        self.assertIn(b"different event", self.prepare(source, expected=2).stderr)
        self.assertIn(b"original recipient", self.prepare(source, "--attempt", "2", expected=2).stderr)
        source.write_bytes(raw)
        second = json.loads(self.prepare(source, "--attempt", "2").stdout)
        self.assertEqual(raw, self.prompt("payload", "--attempt", "2", "--raw").stdout)
        done = json.loads(self.outcome("submitted", "Native spawn returned /root/new_worker.",
                                       "--attempt", "2").stdout)
        self.assertEqual([second["event_id"]], done["refs"])
        for command, tool, key in (("Additional question?", "send_message", "question"),
                                   ("Apply the correction.", "followup_task", "correction"),
                                   ("Independently verify the output.", "spawn_agent", "verification")):
            source.write_text(command, encoding="utf-8")
            target = "/root/verifier" if key == "verification" else "/root/new_worker"
            self.prepare(source, key=key, tool=tool, recipient=target)
            self.assertEqual({"message": command}, json.loads(self.prompt("payload", key=key).stdout))
            self.outcome("submitted", "Native fixture accepted the submission.", key=key)
        _, entries = self.events()
        self.assertEqual(list(range(1, 11)), [event["seq"] for event in entries])
        snapshot = chat.read_text(encoding="utf-8")
        positions = [snapshot.index(f"`{event['event_id']}`") for event in entries]
        self.assertEqual(sorted(positions), positions)
        self.assertEqual(raw, self.prompt("payload", "--raw").stdout)

    def test_projection_failure_recovers_persisted_preparation_without_duplicate(self):
        chat = self.open_room()
        source = self.root / "prompt.txt"
        source.write_bytes(b"Recover from a failed chat projection.")
        chat.unlink()
        chat.mkdir()
        self.assertIn(b"TEAM_CHAT update failed", self.prepare(source, expected=2).stderr)
        self.assertIn(b"TEAM_CHAT update failed", self.prompt("payload", expected=2).stderr)
        chat.rmdir()
        self.assertEqual(1, json.loads(self.prepare(source).stdout)["seq"])
        self.assertEqual(1, len(self.events()[1]))


if __name__ == "__main__":
    unittest.main()
