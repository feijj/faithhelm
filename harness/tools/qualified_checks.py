"""Bounded runner for project-local acceptance profiles."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import platform
import re
import signal
import struct
import subprocess
import sys
import tempfile

from trust_checks import (
    MAX_ARTIFACT_BYTES, WORKER_ENV, TrustError, _parts, _publish_verified, _snapshot,
    _timestamp,
)


CHECK_VERSION = 1
SOURCE_DIR = "harness/evidence/four-gates/inputs"
CANDIDATE_DIR = "harness/evidence/four-gates/candidates"
DELIVERY_DIR = "artifacts/four-gates"
PROFILES = {
    "code-sql": ("sql", "qualified_numeric.py", "FUNCTIONALLY_VERIFIED"),
    "data-reconciliation": ("json", "qualified_numeric.py", "FUNCTIONALLY_VERIFIED"),
    "research-claims": ("json", "qualified_editorial.py", "SOURCE_VERIFIED"),
    "document-pdf": ("pdf", "qualified_editorial.py", "FUNCTIONALLY_VERIFIED"),
}
LEAF = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}\.[a-z]+")
MAX_IMPLEMENTATION_BYTES = 256 * 1024
MAX_LOG_BYTES = 16 * 1024
FRAME = struct.Struct("!III")
# Only the installed, hash-checked implementation is compiled. The input and
# candidate remain byte strings and cannot supply Python imports or paths.
BOOTSTRAP = """
import json, resource, struct, sys, types

stream = sys.stdin.buffer
sizes = struct.unpack("!III", stream.read(12))
if not (0 < sizes[0] <= 262144 and all(0 < size <= 4194304 for size in sizes[1:])):
    sys.exit(2)
implementation, source, candidate = tuple(stream.read(size) for size in sizes)
if tuple(map(len, (implementation, source, candidate))) != sizes or stream.read(1):
    sys.exit(2)
resource.setrlimit(resource.RLIMIT_FSIZE, (32 * 1024 * 1024,) * 2)
module = types.ModuleType("_fei_profile")
sys.modules[module.__name__] = module
exec(compile(implementation, sys.argv[2], "exec"), module.__dict__)
try:
    evidence = module.validate(sys.argv[1], source, candidate)
except ValueError as error:
    print(str(error)[:8192], file=sys.stderr)
    sys.exit(1)
if not isinstance(evidence, dict) or not evidence:
    sys.exit(2)
print(json.dumps(evidence, sort_keys=True, allow_nan=False))
"""


def _namespace(path, directory, suffix):
    parts = _parts(path)
    if "/".join(parts[:-1]) != directory or not LEAF.fullmatch(parts[-1]) or not path.endswith(f".{suffix}"):
        raise TrustError(f"expected a named .{suffix} file directly in {directory}/")


def validate_paths(profile, source, artifact, delivery):
    suffix = PROFILES[profile][0]
    _namespace(source, SOURCE_DIR, "json")
    _namespace(artifact, CANDIDATE_DIR, suffix)
    _namespace(delivery, DELIVERY_DIR, suffix)


def implementation(profile):
    name = PROFILES[profile][1]
    payload = (Path(__file__).resolve().parent / name).read_bytes()
    if not 0 < len(payload) <= MAX_IMPLEMENTATION_BYTES:
        raise TrustError(f"invalid size for installed check implementation: {name}")
    return name, payload, hashlib.sha256(payload).hexdigest()


def _execute(profile, name, implementation_bytes, source, candidate, timeout):
    command = [sys.executable, "-I", "-B", "-S", "-c", BOOTSTRAP, profile, name]
    sizes = FRAME.pack(len(implementation_bytes), len(source), len(candidate))
    with tempfile.TemporaryDirectory(prefix="fei-check-") as scratch:
        # Bound captured output even when a local tool emits excessive diagnostics.
        with tempfile.TemporaryFile(dir=scratch) as out, tempfile.TemporaryFile(dir=scratch) as err:
            with subprocess.Popen(
                command, cwd=scratch, env={**WORKER_ENV, "TMPDIR": scratch},
                stdin=subprocess.PIPE, stdout=out, stderr=err, start_new_session=True,
            ) as process:
                interrupted = None
                try:
                    process.communicate(sizes + implementation_bytes + source + candidate, timeout=timeout)
                except (subprocess.TimeoutExpired, KeyboardInterrupt) as error:
                    interrupted = "TIMEOUT" if isinstance(error, subprocess.TimeoutExpired) else "CANCELLED"
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    process.wait()
            out.seek(0)
            err.seek(0)
            return interrupted, process.returncode, out.read(MAX_LOG_BYTES + 1), err.read(MAX_LOG_BYTES + 1)


def run_check(root, profile, source, artifact, delivery, timeout, source_sha256, implementation_sha256):
    """Check pinned input bytes and record output only if the paths stay current."""
    result = {
        "check_version": CHECK_VERSION, "status": "BLOCKED", "started_at": _timestamp(),
        "environment": {
            "python": platform.python_version(), "platform": platform.system(),
            "architecture": platform.machine(), "isolated_python": True,
            "locale": WORKER_ENV["LC_ALL"], "timezone": WORKER_ENV["TZ"],
        },
        "exit_code": None, "stdout": "", "stderr": "", "input": None, "artifact": None,
    }
    try:
        validate_paths(profile, source, artifact, delivery)
        source_bytes, result["input"], source_version = _snapshot(root, source)
        if result["input"]["sha256"] != source_sha256:
            raise TrustError("checked source differs from the frozen source FACT")
        artifact_bytes, result["artifact"], artifact_version = _snapshot(root, artifact)
        name, payload, checksum = implementation(profile)
        if checksum != implementation_sha256:
            raise TrustError("installed check implementation differs from the frozen runtime")
        interrupted, code, stdout, stderr = _execute(profile, name, payload, source_bytes, artifact_bytes, timeout)
        result.update(exit_code=code, stdout=stdout[:MAX_LOG_BYTES].decode("utf-8", "replace"),
                      stderr=stderr[:MAX_LOG_BYTES].decode("utf-8", "replace"))
        if interrupted:
            result.update(status=interrupted, reason=f"checker {interrupted.lower()} (budget {timeout}s)")
        elif code == 1:
            result.update(status="FAIL", reason=result["stderr"].strip() or "checker rejected candidate")
        elif code != 0:
            raise TrustError(result["stderr"].strip() or f"checker could not run (exit {code})")
        else:
            if len(stdout) > MAX_LOG_BYTES or len(stderr) > MAX_LOG_BYTES:
                raise TrustError("checker exceeded its output limit")
            details = json.loads(stdout)
            if not isinstance(details, dict) or not details:
                raise TrustError("checker returned no execution evidence")
            for relative, key, version in ((source, "input", source_version), (artifact, "artifact", artifact_version)):
                _, current, current_version = _snapshot(root, relative)
                if current != result[key] or current_version != version:
                    raise TrustError(f"file changed during the check: {relative}")
            result.update(status="PASS", reason="candidate satisfies the registered check", evidence=details)
    except (OSError, ValueError) as error:
        result.update(status="BLOCKED", reason=str(error))
    except KeyboardInterrupt:
        result.update(status="CANCELLED", reason="checker was cancelled")
    result["finished_at"] = _timestamp()
    return result


def deliver_local(root, profile, source, candidate, destination, expected_artifact):
    validate_paths(profile, source, candidate, destination)
    return _publish_verified(root, candidate, destination, expected_artifact, create_parents=True)
