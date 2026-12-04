"""Registered read-only checks and bounded local release-inventory delivery."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import platform
import re
import stat
import struct
import subprocess
import sys
from uuid import uuid4
from zipfile import BadZipFile, ZIP_DEFLATED, ZIP_STORED, ZipFile
from zlib import error as CompressionError


CHECK_ID = "release-inventory"
CHECK_VERSION = 1
RELEASE_PATH = "artifacts/faithhelm-claude-code.zip"
CANDIDATE_DIR = "harness/evidence/release-inventory/candidates"
DELIVERY_DIR = "artifacts/release-inventory"
MAX_ARCHIVE_BYTES = 8 * 1024 * 1024
MAX_ARTIFACT_BYTES = 4 * 1024 * 1024
MAX_EXPANDED_BYTES = 64 * 1024 * 1024
MAX_MEMBERS = 4096
CHUNK_SIZE = 65536
DIR_FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
READ_FLAGS = os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW
LEAF = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,79}\.json")
WORKER_MODE = "--release-inventory-worker"
WORKER_ENV = {"LC_ALL": "C", "TZ": "UTC"}
FRAME = struct.Struct("!II")


class TrustError(ValueError):
    """The runner could not safely verify or deliver the requested artifact."""


def _parts(relative):
    if not isinstance(relative, str) or any(ord(char) < 32 or ord(char) == 127 for char in relative):
        raise TrustError("expected a project-relative file path")
    parts = relative.split("/")
    if any(part in ("", ".", "..") for part in parts) or ":" in relative or "\\" in relative:
        raise TrustError("expected a project-relative file path without traversal")
    return parts


def _validate_namespace(path, directory):
    parts = _parts(path)
    if "/".join(parts[:-1]) != directory or not LEAF.fullmatch(parts[-1]):
        raise TrustError(f"expected a named JSON file directly in {directory}/")


def validate_paths(source, artifact, delivery):
    if source != RELEASE_PATH:
        raise TrustError(f"release inventory input must be {RELEASE_PATH}")
    _validate_namespace(artifact, CANDIDATE_DIR)
    _validate_namespace(delivery, DELIVERY_DIR)


@contextmanager
def _directory(root, parts, *, create_last=False, create_parents=False):
    """Open each directory without following links and pin the final descriptor."""
    fd = os.open(root, DIR_FLAGS)
    try:
        for index, part in enumerate(parts):
            if create_parents or (create_last and index == len(parts) - 1):
                try:
                    os.mkdir(part, mode=0o755, dir_fd=fd)
                except FileExistsError:
                    pass
                else:
                    os.fsync(fd)
            child = os.open(part, DIR_FLAGS, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


def _identity(metadata):
    return metadata.st_dev, metadata.st_ino


def _version(metadata):
    return _identity(metadata), metadata.st_size, metadata.st_mtime_ns, metadata.st_ctime_ns


def _record(relative, data):
    return {"path": relative, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def _snapshot(root, relative, *, missing_ok=False):
    parts = _parts(relative)
    limit = MAX_ARCHIVE_BYTES if relative == RELEASE_PATH else MAX_ARTIFACT_BYTES
    opened = False
    try:
        with _directory(root, parts[:-1]) as parent:
            fd = os.open(parts[-1], READ_FLAGS, dir_fd=parent)
            opened = True
            try:
                before = os.fstat(fd)
                if not stat.S_ISREG(before.st_mode) or before.st_nlink != 1:
                    raise TrustError(f"expected a regular file with one link: {relative}")
                if not 0 < before.st_size <= limit:
                    raise TrustError(f"file is empty or exceeds {limit} bytes: {relative}")
                with os.fdopen(fd, "rb", closefd=False) as stream:
                    payload = stream.read(limit + 1)
                after = os.fstat(fd)
            finally:
                os.close(fd)
            with _directory(root, parts[:-1]) as current_parent:
                current = os.stat(parts[-1], dir_fd=current_parent, follow_symlinks=False)
                if _identity(os.fstat(parent)) != _identity(os.fstat(current_parent)):
                    raise TrustError(f"file directory changed while reading: {relative}")
            version = _version(before)
            if not version == _version(after) == _version(current) or len(payload) != before.st_size:
                raise TrustError(f"file changed while reading: {relative}")
            return payload, _record(relative, payload), version
    except FileNotFoundError as error:
        if missing_ok and not opened:
            return None
        raise TrustError(f"file is missing: {relative}") from error
    except OSError as error:
        raise TrustError(f"cannot read {relative}: {error.strerror}") from error


def file_record(root, relative, *, missing_ok=False):
    """Hash a current nonempty workspace file, optionally allowing its absence."""
    snapshot = _snapshot(root, relative, missing_ok=missing_ok)
    return None if snapshot is None else snapshot[1]


def _inventory(archive):
    """Read each regular ZIP member in bounded chunks without extracting it."""
    with ZipFile(BytesIO(archive)) as zipped:
        members = zipped.infolist()
        if not 0 < len(members) <= MAX_MEMBERS:
            raise TrustError("release ZIP is empty or exceeds its member limit")
        if sum(member.file_size for member in members) > MAX_EXPANDED_BYTES:
            raise TrustError("release ZIP exceeds its uncompressed size limit")

        files = []
        paths = set()
        for member in members:
            name = member.filename[:-1] if member.is_dir() else member.filename
            _parts(name)
            if member.orig_filename != member.filename or len(name.encode("utf-8")) > 512 or name in paths:
                raise TrustError("release ZIP includes a duplicate or invalid member path")
            paths.add(name)
            kind = stat.S_IFMT(member.external_attr >> 16) if member.create_system == 3 else 0
            expected_kind = stat.S_IFDIR if member.is_dir() else stat.S_IFREG
            if kind not in (0, expected_kind) or (member.is_dir() and member.file_size):
                raise TrustError("release ZIP includes a non-regular member")
            if member.compress_type not in (ZIP_STORED, ZIP_DEFLATED) or member.flag_bits & 1:
                raise TrustError("release ZIP includes an unsupported ZIP encoding")
            if member.compress_type == ZIP_STORED and member.compress_size != member.file_size:
                raise TrustError("stored ZIP member has inconsistent sizes")

            digest = hashlib.sha256()
            size = 0
            with zipped.open(member) as stream:
                for chunk in iter(lambda: stream.read(CHUNK_SIZE), b""):
                    size += len(chunk)
                    if size > member.file_size:
                        raise TrustError("release ZIP member exceeds its declared size")
                    digest.update(chunk)
            if size != member.file_size:
                raise TrustError("release ZIP member size differs from its header")
            if not member.is_dir():
                files.append({"path": name, "bytes": size, "sha256": digest.hexdigest()})

        if not files:
            raise TrustError("release ZIP includes no files")
        file_names = {entry["path"] for entry in files}
        for name in paths:
            parts = name.split("/")
            if any("/".join(parts[:index]) in file_names for index in range(1, len(parts))):
                raise TrustError("release ZIP uses a file as a directory")

        return {
            "schema_version": 1,
            "archive": _record(RELEASE_PATH, archive),
            "member_count": len(members),
            "file_count": len(files),
            "directory_count": len(members) - len(files),
            "files": sorted(files, key=lambda entry: entry["path"]),
        }


def _worker():
    """Private subprocess entry point, with only framed file snapshots as input."""
    stream = sys.stdin.buffer
    header = stream.read(FRAME.size)
    if len(header) != FRAME.size:
        print("invalid runner input frame", file=sys.stderr)
        return 2
    source_size, artifact_size = FRAME.unpack(header)
    if not 0 < source_size <= MAX_ARCHIVE_BYTES or not 0 < artifact_size <= MAX_ARTIFACT_BYTES:
        print("runner input frame exceeds file bounds", file=sys.stderr)
        return 2
    archive, artifact = stream.read(source_size), stream.read(artifact_size)
    if len(archive) != source_size or len(artifact) != artifact_size or stream.read(1):
        print("incomplete or unexpected runner input", file=sys.stderr)
        return 2

    try:
        expected = _inventory(archive)
    except TrustError as error:
        print(str(error), file=sys.stderr)
        return 2
    except (BadZipFile, CompressionError, EOFError, NotImplementedError, OSError, RuntimeError, ValueError):
        print("release ZIP could not be read and verified", file=sys.stderr)
        return 2
    canonical = json.dumps(expected, sort_keys=True, separators=(",", ":")) + "\n"
    if artifact != canonical.encode("ascii"):
        print("candidate differs from the canonical inventory of the reopened ZIP", file=sys.stderr)
        return 1
    print(f"Verified {expected['file_count']} files and {expected['member_count']} ZIP members "
          f"for SHA-256 {expected['archive']['sha256']}.")
    return 0


def _worker_command():
    return [sys.executable, "-I", "-B", "-S", str(Path(__file__).resolve()), WORKER_MODE]


def _execute(root, payload, timeout_seconds):
    with subprocess.Popen(
        _worker_command(), cwd=root, env=WORKER_ENV, stdin=subprocess.PIPE,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE,
    ) as process:
        interrupted = None
        try:
            stdout, stderr = process.communicate(payload, timeout=timeout_seconds)
        except (subprocess.TimeoutExpired, KeyboardInterrupt) as error:
            interrupted = "TIMEOUT" if isinstance(error, subprocess.TimeoutExpired) else "CANCELLED"
            process.kill()
            stdout, stderr = process.communicate()
        return interrupted, process.returncode, stdout.decode("utf-8", "replace"), stderr.decode("utf-8", "replace")


def _timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def run_check(root, source, artifact, timeout_seconds):
    """Run the registered check on pinned snapshots and confirm paths stayed current."""
    if type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 60:
        raise TrustError("check timeout must be an integer between 1 and 60 seconds")
    result = {
        "check_version": CHECK_VERSION,
        "status": "BLOCKED",
        "started_at": _timestamp(),
        "environment": {
            "python": platform.python_version(),
            "platform": platform.system(),
            "architecture": platform.machine(),
            "isolated_python": True,
            "locale": WORKER_ENV["LC_ALL"],
            "timezone": WORKER_ENV["TZ"],
        },
        "exit_code": None, "stdout": "", "stderr": "", "input": None, "artifact": None,
    }
    try:
        validate_paths(source, artifact, f"{DELIVERY_DIR}/inventory.json")
        archive, result["input"], input_version = _snapshot(root, source)
        candidate, result["artifact"], artifact_version = _snapshot(root, artifact)
        payload = FRAME.pack(len(archive), len(candidate)) + archive + candidate
        interrupted, exit_code, stdout, stderr = _execute(root, payload, timeout_seconds)
        result.update(exit_code=exit_code, stdout=stdout, stderr=stderr)
        if interrupted == "TIMEOUT":
            result.update(status=interrupted, reason=f"checker exceeded its {timeout_seconds}-second timeout")
        elif interrupted == "CANCELLED":
            result.update(status=interrupted, reason="checker was cancelled")
        elif exit_code != 0:
            result.update(status="FAIL", reason=stderr.strip() or f"checker exited with status {exit_code}")
        else:
            for relative, key, version in ((source, "input", input_version), (artifact, "artifact", artifact_version)):
                _, current, current_version = _snapshot(root, relative)
                if current != result[key] or current_version != version:
                    raise TrustError(f"file changed during the check: {relative}")
            if not stdout.strip():
                raise TrustError("checker returned no execution evidence")
            result.update(status="PASS", reason="candidate matches the canonical inventory of the reopened ZIP")
    except (TrustError, OSError) as error:
        result.update(status="BLOCKED", reason=str(error))
    except KeyboardInterrupt:
        result.update(status="CANCELLED", reason="checker was cancelled")
    result["finished_at"] = _timestamp()
    return result


def deliver_local(root, source, destination, expected_artifact):
    """Publish verified bytes without overwriting an existing destination."""
    validate_paths(RELEASE_PATH, source, destination)
    return _publish_verified(root, source, destination, expected_artifact)


def _publish_verified(root, source, destination, expected_artifact, *, create_parents=False):
    """Copy checked bytes atomically after the driver has validated the paths."""
    artifact, record, version = _snapshot(root, source)
    if record != expected_artifact:
        raise TrustError("candidate no longer matches verified delivery bytes")
    expected_delivery = {**record, "path": destination}
    delivered = file_record(root, destination, missing_ok=True)
    if delivered is not None:
        if delivered != expected_delivery:
            raise TrustError("delivery destination collides with a different file")
        return delivered
    parts = _parts(destination)
    staged = f".inventory-{uuid4().hex}.tmp"

    try:
        with _directory(root, parts[:-1], create_last=True, create_parents=create_parents) as parent:
            fd = os.open(staged, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=parent)
            try:
                with os.fdopen(fd, "wb") as stream:
                    stream.write(artifact)
                    stream.flush()
                    os.fsync(stream.fileno())
                    staged_version = _version(os.fstat(stream.fileno()))
                _, current, current_version = _snapshot(root, source)
                if current != record or current_version != version:
                    raise TrustError("candidate changed during delivery")
                with _directory(root, parts[:-1]) as current_parent:
                    if _identity(os.fstat(parent)) != _identity(os.fstat(current_parent)):
                        raise TrustError("delivery directory changed during delivery")
                    if _version(os.stat(staged, dir_fd=parent, follow_symlinks=False)) != staged_version:
                        raise TrustError("staged inventory changed during delivery")
                    try:
                        os.link(staged, parts[-1], src_dir_fd=parent, dst_dir_fd=current_parent, follow_symlinks=False)
                    except FileExistsError:
                        pass
            finally:
                os.unlink(staged, dir_fd=parent)
                os.fsync(parent)
    except OSError as error:
        raise TrustError(f"cannot write delivery in {destination}: {error.strerror}") from error

    delivered = file_record(root, destination)
    if delivered != expected_delivery:
        raise TrustError("delivery destination collides with a different file")
    return delivered


if __name__ == "__main__":
    if sys.argv[1:] == [WORKER_MODE]:
        sys.exit(_worker())
    sys.exit("Use task_ledger.py run-check to invoke the registered release-inventory check.")
