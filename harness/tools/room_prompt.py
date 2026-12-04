#!/usr/bin/env python3
"""Record the COS's exact native message and the observed submission outcome."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

TOOLS = Path(__file__).resolve().parent
CLAUDE = (TOOLS / "claude_observation.py").is_file()
if (TOOLS / "_task_ledger.py").is_file():
    from _task_ledger import GateError, Ledger, require, serialized
    from task_ledger import project_root as find_project_root
else:
    from task_ledger import GateError, Ledger, require, serialized

    def find_project_root(start):
        return Path(__file__).resolve().parents[2]


NATIVE_TOOLS = (("claude --agent", "claude --resume", "Agent", "SendMessage") if CLAUDE
                else ("spawn_agent", "followup_task", "send_message"))
PROTOCOL = "claude-code-v1" if CLAUDE else 2
KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
ACTOR = KEY if CLAUDE else re.compile(r"(?:/[A-Za-z0-9_-]+)+")


def event_key(key, attempt, phase):
    return f"cos-native-prompt:{key}:{attempt}:{phase}"


class PromptJournal(Ledger):
    @staticmethod
    def _entry(room, actor, key, attempt, phase):
        identity = event_key(key, attempt, phase)
        return next((entry for entry in room["events"]
                     if entry["actor"] == actor and entry["key"] == identity), None)

    def _post(self, task, actor, kind, topic, body, key, recipient, refs):
        cursor = len(self._room(task)["events"])
        entry = self._room_event(task, actor, kind, topic, body, key, recipient, refs)
        if entry["seq"] > cursor:
            self._write(task, require_chat=True)
        else:
            self._refresh_team_chat(task, required=True)
        return entry

    @serialized
    def prepare(self, task_id, actor, key, attempt, recipient, tool, source):
        task = self._load(task_id)
        actor = self._orchestrator(task, actor)
        room = self._room(task)
        require(task.get("team_protocol") == PROTOCOL, "native prompt recording requires a supported team room")
        require(ACTOR.fullmatch(recipient) and recipient != actor, "expected a canonical native teammate address")
        raw = source.read_bytes()
        body = raw.decode("utf-8")
        require(bool(body.strip()) and "\0" not in body, "expected a nonblank UTF-8 prompt without NUL bytes")
        refs = [f"Native tool {tool}", f"UTF-8 bytes {len(raw)}", f"SHA-256 {sha256(raw).hexdigest()}"]
        topic = f"Native {tool} · {key} · attempt {attempt} · prepared"
        if attempt > 1:
            previous = self._entry(room, actor, key, attempt - 1, "prepared")
            result = self._entry(room, actor, key, attempt - 1, "outcome")
            require(previous and result and result["topic"].endswith(" · failed"),
                    "retry requires a recorded failed outcome for the previous attempt")
            require((previous["recipient"], previous["text"], previous["refs"]) == (recipient, body, refs),
                    "retry must reuse the original recipient, tool and exact prompt text; use a new key for changes")
        return self._post(task, actor, "dispatch", topic, body, event_key(key, attempt, "prepared"), recipient, refs)

    @serialized
    def payload(self, task_id, actor, key, attempt, *, inspect=False):
        task = self._load(task_id)
        actor = self._orchestrator(task, actor)
        room = self._room(task)
        entry = self._entry(room, actor, key, attempt, "prepared")
        require(entry, "prepare this prompt attempt before retrieving its payload")
        require(inspect or self._entry(room, actor, key, attempt, "outcome") is None,
                "this attempt already has an outcome; use --raw to inspect the stored body")
        self._refresh_team_chat(task, required=True)
        return entry["text"]

    @serialized
    def outcome(self, task_id, actor, key, attempt, state, result):
        task = self._load(task_id)
        actor = self._orchestrator(task, actor)
        prepared = self._entry(self._room(task), actor, key, attempt, "prepared")
        require(prepared, "record a prepared prompt before its outcome")
        require(bool(result.strip()), "record the observed native tool result")
        topic = f"Native prompt · {key} · attempt {attempt} · {state}"
        return self._post(task, actor, "status", topic, result, event_key(key, attempt, "outcome"),
                          prepared["recipient"], [prepared["event_id"]])


def metadata(entry):
    return {field: entry[field] for field in ("event_id", "seq", "recipient", "topic", "refs")}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--store", type=Path, help="explicit store of the ledger that owns this task")
    parser.add_argument("--project-root", type=Path, help="project root of the task")
    commands = parser.add_subparsers(dest="command", required=True)
    for command in ("prepare", "payload", "outcome"):
        sub = commands.add_parser(command, allow_abbrev=False)
        sub.add_argument("task_id")
        sub.add_argument("--actor", required=True, help="recorded COS address")
        sub.add_argument("--key", required=True, help="stable identifier for one logical prompt")
        sub.add_argument("--attempt", type=int, default=1)
        if command == "prepare":
            sub.add_argument("--recipient", required=True, help="canonical native teammate address")
            sub.add_argument("--tool", required=True, choices=NATIVE_TOOLS)
            sub.add_argument("--source", required=True, type=Path, help="file containing the exact UTF-8 prompt")
        elif command == "payload":
            sub.add_argument("--raw", action="store_true", help="inspect the exact stored bytes, including closed attempts")
        else:
            sub.add_argument("--state", required=True, choices=("submitted", "failed"))
            sub.add_argument("--result", required=True, help="observation from the actual native tool response")
    args = parser.parse_args(argv)
    project = args.project_root.expanduser().resolve() if args.project_root else find_project_root(Path.cwd().resolve())
    local = project / "harness/tools/task_ledger.py"
    if CLAUDE:
        relative = "fei-harness/.state/tasks"
    else:
        relative = "harness/.state/tasks" if local.is_file() else ".fei-harness/tasks"
    store = args.store if args.store is not None else project / relative
    journal = PromptJournal(store) if CLAUDE else PromptJournal(store, project)
    identity = (args.task_id, args.actor, args.key, args.attempt)
    try:
        require(KEY.fullmatch(args.key) and args.attempt >= 1, "expected a stable key and a positive attempt number")
        if args.command == "prepare":
            entry = journal.prepare(*identity, args.recipient, args.tool, args.source)
        elif args.command == "outcome":
            entry = journal.outcome(*identity, args.state, args.result)
        else:
            body = journal.payload(*identity, inspect=args.raw)
            encoded = body if args.raw else json.dumps({"message": body}, ensure_ascii=False) + "\n"
            sys.stdout.buffer.write(encoded.encode("utf-8"))
            return 0
        print(json.dumps(metadata(entry), ensure_ascii=False))
    except (GateError, OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
