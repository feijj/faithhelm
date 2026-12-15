"""Check an artifact against a frozen source in the current project."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import sys

from local_files import json_bytes
import qualified_checks
from trust_checks import _snapshot


INSTALL = Path(__file__).resolve().parent
CHECK_TIMEOUT = 30


def digest(data: bytes) -> str:
    return sha256(data).hexdigest()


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

    args = parser.parse_args()
    try:
        return args.run(args)
    except (OSError, ValueError, KeyError) as error:
        print(f"FaithHelm: {error}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
