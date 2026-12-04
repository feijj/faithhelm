"""Run a portable FaithHelm evidence check or inspect a local COS prompt room."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
from hashlib import sha256
import json
from pathlib import Path
import re
import sys

from local_files import json_bytes, local_path, write_new, write_view
import qualified_checks
from trust_checks import _snapshot


INSTALL = Path(__file__).resolve().parent
MAX_PROMPT_BYTES = 16 * 1024
RECORD_ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}", re.ASCII)
CHECK_TIMEOUT = 30


def read_bounded(path: Path, limit: int) -> bytes:
    if not path.is_file():
        raise ValueError(f"expected a regular file: {path}")
    with path.open("rb") as file:
        data = file.read(limit + 1)
    if not 0 < len(data) <= limit:
        raise ValueError(f"file is empty or exceeds {limit} bytes: {path}")
    return data


def digest(data: bytes) -> str:
    return sha256(data).hexdigest()


def iso_time() -> str:
    return datetime.now(timezone.utc).isoformat()


def identifier(value: str) -> str:
    if not RECORD_ID.fullmatch(value):
        raise argparse.ArgumentTypeError("use 1–64 letters, digits, underscores or hyphens, starting with a letter or digit")
    return value


def short_text(value: str) -> str:
    if not value.strip() or len(value) > 240 or not value.isprintable():
        raise argparse.ArgumentTypeError("provide 1–240 printable characters")
    return value


def room_dir(task: str) -> Path:
    return local_path(INSTALL, Path("tasks") / task / "prompts")


def room_record(task: str, name: str, kind: str) -> Path:
    relative = Path("tasks") / task / "prompts" / f"{name}.{kind}.json"
    return local_path(INSTALL, relative)


@contextmanager
def lock_room(task: str):
    path = local_path(INSTALL, Path("tasks") / task / ".room.lock")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        view = local_path(INSTALL, Path("tasks") / task / "TEAM_CHAT.md")
        if view.exists():
            if not view.is_file():
                raise ValueError(f"expected a generated room file: {view}")
            with view.open("rb") as existing:
                heading = f"# FaithHelm prompt room · {task}\n".encode("utf-8")
                if existing.read(len(heading)) != heading:
                    raise ValueError(f"room view conflicts with an existing file: {view}")
        yield view


def snapshot(path: Path):
    project = INSTALL.parent
    relative = path.absolute().relative_to(project).as_posix()
    return _snapshot(project, relative)


def check(args: argparse.Namespace) -> int:
    result = {"profile": args.profile, "source": args.source.name, "candidate": args.candidate.name}
    try:
        pins = json.loads((INSTALL / "CHECKERS.json").read_bytes())
        for name in ("qualified_checks.py", "trust_checks.py"):
            if digest((INSTALL / name).read_bytes()) != pins[name]:
                raise ValueError(f"installed runner differs from its installation digest: {name}")
        name, implementation, checker_sha256 = qualified_checks.implementation(args.profile)
        if checker_sha256 != pins[name] or (args.checker_sha256 and checker_sha256 != args.checker_sha256):
            raise ValueError(f"installed checker differs from the frozen implementation: {name}")
        source_snapshot = snapshot(args.source)
        candidate_snapshot = snapshot(args.candidate)
        source, source_info, _ = source_snapshot
        candidate, candidate_info, _ = candidate_snapshot
        result.update(source_sha256=source_info["sha256"], candidate_sha256=candidate_info["sha256"],
                      checker_sha256=checker_sha256, checker=name, runner_sha256=pins["qualified_checks.py"],
                      expected_source_sha256=args.source_sha256)
        if result["source_sha256"] != args.source_sha256:
            raise ValueError("source SHA-256 differs from the frozen input")
        if args.candidate_sha256 and result["candidate_sha256"] != args.candidate_sha256:
            raise ValueError("candidate SHA-256 differs from the frozen candidate")
        interrupted, code, stdout, stderr = qualified_checks._execute(
            args.profile, name, implementation, source, candidate, CHECK_TIMEOUT,
        )
        reason = stderr.decode("utf-8", "replace").strip()
        if interrupted:
            result.update(verdict=interrupted, reason=f"checker {interrupted.lower()}")
        elif code == 1:
            result.update(verdict="FAIL", reason=reason or "checker rejected candidate")
        elif code != 0:
            raise ValueError(reason or f"checker failed to run (exit {code})")
        else:
            if snapshot(args.source)[1:] != source_snapshot[1:] or snapshot(args.candidate)[1:] != candidate_snapshot[1:]:
                raise ValueError("source or candidate changed during the check")
            metrics = json.loads(stdout)
            if not isinstance(metrics, dict) or not metrics:
                raise ValueError("checker returned no execution evidence")
            result.update(verdict="PASS", metrics=metrics)
    except (OSError, ValueError, KeyError) as error:
        result.update(verdict="BLOCKED", reason=str(error))
    sys.stdout.buffer.write(json_bytes(result))
    return 0 if result["verdict"] == "PASS" else 1


def prepare(args: argparse.Namespace) -> int:
    body = read_bounded(args.file, MAX_PROMPT_BYTES)
    path = room_record(args.task, args.id, "prompt")
    record = {"id": args.id, "to": args.to, "prepared_at": iso_time(),
              "bytes": len(body), "sha256": digest(body), "text": body.decode("utf-8")}
    with lock_room(args.task) as view:
        save_record(path, record, "prepared_at")
        refresh_room(args.task, view)
    print(f"Prepared {args.id} ({record['sha256']})")
    return 0


def load_prompt(task: str, name: str) -> tuple[dict, bytes]:
    path = room_record(task, name, "prompt")
    record = json.loads(path.read_bytes())
    body = record["text"].encode("utf-8")
    if len(body) != record["bytes"] or digest(body) != record["sha256"]:
        raise ValueError(f"prompt integrity check failed: {name}")
    return record, body


def payload(args: argparse.Namespace) -> int:
    _, body = load_prompt(args.task, args.id)
    sys.stdout.buffer.write(body)
    return 0


def record_outcome(args: argparse.Namespace) -> int:
    prompt, _ = load_prompt(args.task, args.id)
    path = room_record(args.task, args.id, "outcome")
    record = {"state": args.state, "observation": args.observation, "recorded_at": iso_time(),
              "prompt_sha256": prompt["sha256"]}
    with lock_room(args.task) as view:
        save_record(path, record, "recorded_at")
        refresh_room(args.task, view)
    print(f"Recorded {args.state} for {args.id}")
    return 0


def save_record(path: Path, record: dict, timestamp: str) -> None:
    if path.exists():
        existing = json.loads(path.read_bytes())
        record[timestamp] = existing[timestamp]
        if existing != record:
            raise ValueError(f"conflicting record for {path.name}; use a new prompt ID for a new attempt")
        return
    write_new(path, json_bytes(record))


def refresh_room(task: str, view: Path) -> bytes:
    names = (path.name.removesuffix(".prompt.json") for path in room_dir(task).glob("*.prompt.json"))
    records = sorted((load_prompt(task, name)[0] for name in names),
                     key=lambda record: (record["prepared_at"], record["id"]))
    sections = [f"# FaithHelm prompt room · {task}\n"]
    for record in records:
        path = room_record(task, record["id"], "outcome")
        state = "prepared"
        observation = ""
        if path.exists():
            outcome = json.loads(path.read_bytes())
            if outcome["prompt_sha256"] != record["sha256"]:
                raise ValueError(f"outcome does not match prompt: {record['id']}")
            state = outcome["state"]
            observation = f"\n\n{outcome['recorded_at']} · {outcome['observation']}"
        prompt = record["text"]
        longest_fence = max((len(run) for run in re.findall(r"`+", prompt)), default=0)
        fence = "`" * max(3, longest_fence + 1)
        line_end = "" if prompt.endswith("\n") else "\n"
        sections.extend((f"\n## {record['id']} → {record['to']} · {state}\n",
                         f"\n{record['prepared_at']} · SHA-256 `{record['sha256']}`{observation}\n",
                         f"\n{fence}text\n{prompt}{line_end}{fence}\n"))
    rendered = "".join(sections).encode("utf-8")
    write_view(view, rendered)
    return rendered


def room(args: argparse.Namespace) -> int:
    with lock_room(args.task) as view:
        sys.stdout.buffer.write(refresh_room(args.task, view))
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)

    command = commands.add_parser("check", help="compare a candidate against a frozen source")
    command.add_argument("profile", choices=qualified_checks.PROFILES)
    command.add_argument("--source", required=True, type=Path)
    command.add_argument("--source-sha256", required=True)
    command.add_argument("--candidate", required=True, type=Path)
    command.add_argument("--candidate-sha256", help="require the candidate hash from a previous receipt")
    command.add_argument("--checker-sha256", help="require the validator hash from a previous receipt")
    command.set_defaults(run=check)

    command = commands.add_parser("prepare-prompt", help="record an exact outbound prompt before sending")
    command.add_argument("--task", required=True, type=identifier)
    command.add_argument("--id", required=True, type=identifier)
    command.add_argument("--to", required=True, type=short_text)
    command.add_argument("--file", required=True, type=Path)
    command.set_defaults(run=prepare)

    command = commands.add_parser("prompt-payload", help="write the original prepared UTF-8 bytes to stdout")
    command.add_argument("--task", required=True, type=identifier)
    command.add_argument("--id", required=True, type=identifier)
    command.set_defaults(run=payload)

    command = commands.add_parser("record-outcome", help="record the observed result of one send attempt")
    command.add_argument("--task", required=True, type=identifier)
    command.add_argument("--id", required=True, type=identifier)
    command.add_argument("--state", required=True, choices=("submitted", "failed", "unknown"))
    command.add_argument("--observation", required=True, type=short_text)
    command.set_defaults(run=record_outcome)

    command = commands.add_parser("room", help="render the task's prompts and reported send outcomes")
    command.add_argument("--task", required=True, type=identifier)
    command.set_defaults(run=room)

    args = parser.parse_args()
    try:
        return args.run(args)
    except (OSError, ValueError, KeyError) as error:
        print(f"FaithHelm: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
