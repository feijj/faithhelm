#!/usr/bin/env python3
"""Install FaithHelm in an existing Claude Code project."""

import argparse
from contextlib import ExitStack, contextmanager
from hashlib import sha256
import os
from pathlib import Path
import re
import stat
import sys
from uuid import uuid4


VENDOR_PATH = Path("fei-harness/vendor/superpowers")
VENDOR_SOURCE = Path("vendor/superpowers")
PROMPT_RECORDER = Path("fei-harness/tools/room_prompt.py")
PAYLOAD_PATHS = (
    ".claude/agents/fei-explorer.md",
    ".claude/agents/fei-verifier.md",
    ".claude/agents/fei-worker.md",
    ".claude/rules/fei-harness.md",
    ".claude/skills/fei-context-recovery/SKILL.md",
    ".claude/skills/fei-evals/SKILL.md",
    ".claude/skills/fei-intent-router/SKILL.md",
    ".claude/skills/fei-orchestrate/SKILL.md",
    ".claude/skills/fei-reflect-correct/SKILL.md",
    ".claude/skills/fei-verification/SKILL.md",
    "fei-harness/.gitignore",
    "fei-harness/LICENSE",
    "fei-harness/THIRD_PARTY_NOTICES.md",
    "fei-harness/docs/ACCEPTANCE.md",
    "fei-harness/docs/CLAUDE_NATIVE_MAPPING.md",
    "fei-harness/docs/COS_MODEL.md",
    "fei-harness/docs/FEATURE_MAP.md",
    "fei-harness/docs/LEDGER.md",
    "fei-harness/docs/OPERATING_MODEL.md",
    "fei-harness/docs/SKILL_LIFECYCLE.md",
    "fei-harness/docs/SUPERPOWERS_REVIEW.md",
    "fei-harness/docs/TEAM_ROOM.md",
    "fei-harness/docs/WORK_PACKAGE_BRIEFS.md",
    "fei-harness/evals/BEHAVIOR_CASES.md",
    "fei-harness/templates/FEATURE_MAP.md",
    "fei-harness/templates/LEARNING_RECORD.md",
    "fei-harness/templates/PHASE_CONTRACT.md",
    "fei-harness/templates/PROJECT_CHARTER.md",
    "fei-harness/templates/ROUTING_RECEIPT.json",
    "fei-harness/templates/SKILL_CANDIDATE.md",
    "fei-harness/templates/TASK_CONTRACT.json",
    "fei-harness/templates/VERIFICATION_RECEIPT.md",
    "fei-harness/templates/WORK_RECEIPT.md",
    "fei-harness/tests/test_task_ledger.py",
    "fei-harness/tools/claude_observation.py",
    "fei-harness/tools/task_ledger.py",
    "fei-harness/tools/team_runtime.py",
)


@contextmanager
def directory(path, parent_fd=None):
    """Keep directory operations anchored even if a path gets replaced."""
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent_fd)
    try:
        yield fd
    finally:
        os.close(fd)


@contextmanager
def parent_directory(root_fd, relative, *, create=False):
    with ExitStack() as stack:
        fd = root_fd
        for name in relative.parent.parts:
            if create:
                try:
                    os.mkdir(name, dir_fd=fd)
                except FileExistsError:
                    pass
            try:
                fd = stack.enter_context(directory(name, fd))
            except NotADirectoryError as error:
                raise ValueError(f"expected a directory without symlinks for {relative}") from error
        yield fd


def existing_file(parent_fd, relative):
    """Read a regular file or return None when the file is absent."""
    try:
        file_info = os.stat(relative.name, dir_fd=parent_fd, follow_symlinks=False)
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(file_info.st_mode):
        raise ValueError(f"expected a regular file without symlinks at {relative}")
    fd = os.open(relative.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent_fd)
    with os.fdopen(fd, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            raise ValueError(f"expected a regular file at {relative}")
        return stream.read()


def read_payload(source_fd, paths):
    files = {}
    for name in paths:
        relative = Path(name)
        try:
            with parent_directory(source_fd, relative) as parent_fd:
                data = existing_file(parent_fd, relative)
        except FileNotFoundError:
            data = None
        if data is None:
            raise ValueError(f"missing release file: {relative}")
        files[relative] = data
    return files


def read_superpowers(source_fd, root):
    manifest_path = root / "SHA256SUMS"
    metadata = read_payload(source_fd, (manifest_path, root / "UPSTREAM.md"))
    checksums = {}
    for line in metadata[manifest_path].decode("ascii").splitlines():
        digest, separator, name = line.partition("  ")
        relative = Path(name)
        valid_path = relative == Path("LICENSE") or (
            len(relative.parts) >= 3 and relative.parts[0] == "skills"
        )
        if (not separator or not re.fullmatch(r"[0-9a-f]{64}", digest)
                or not valid_path or relative.as_posix() != name or ".." in relative.parts
                or relative in checksums):
            raise ValueError("invalid Superpowers checksum manifest")
        checksums[relative] = digest
    if Path("LICENSE") not in checksums or not any(path.match("skills/*/SKILL.md") for path in checksums):
        raise ValueError("incomplete Superpowers checksum manifest")

    files = read_payload(source_fd, (root / path for path in checksums))
    for path, expected in checksums.items():
        if sha256(files[root / path]).hexdigest() != expected:
            raise ValueError(f"Superpowers checksum mismatch: {path}")
    return {VENDOR_PATH / path.relative_to(root): data for path, data in (metadata | files).items()}


def read_install_payload(source):
    with directory(source) as source_fd:
        files = read_payload(source_fd, PAYLOAD_PATHS)
        if source.parts[-3:] == ("harness", "ports", "claude-code") and not (source / VENDOR_PATH).exists():
            with directory(source.parents[1]) as harness_fd:
                vendor = read_superpowers(harness_fd, VENDOR_SOURCE)
                recorder = read_payload(harness_fd, ("tools/room_prompt.py",))[Path("tools/room_prompt.py")]
        else:
            vendor = read_superpowers(source_fd, VENDOR_PATH)
            recorder = read_payload(source_fd, (PROMPT_RECORDER,))[PROMPT_RECORDER]
    return files | vendor | {PROMPT_RECORDER: recorder}


def payload_mode(relative, data):
    if VENDOR_PATH in relative.parents and data.startswith(b"#!"):
        return 0o755
    return 0o644


def compare_file(root_fd, relative, data):
    try:
        with parent_directory(root_fd, relative) as parent_fd:
            current = existing_file(parent_fd, relative)
    except FileNotFoundError:
        return False
    if current is None:
        return False
    if current != data:
        raise ValueError(f"project file differs from the release: {relative}")
    return True


def add_file(root_fd, relative, data):
    """Publish a complete file once, using an exclusive link."""
    with parent_directory(root_fd, relative, create=True) as parent_fd:
        temporary = f".fei-install-{uuid4().hex}"
        fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_EXCL,
                     payload_mode(relative, data), dir_fd=parent_fd)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(data)
            try:
                os.link(temporary, relative.name, src_dir_fd=parent_fd, dst_dir_fd=parent_fd,
                        follow_symlinks=False)
            except FileExistsError:
                if existing_file(parent_fd, relative) == data:
                    return False
                raise ValueError(f"project file appeared during installation: {relative}") from None
        finally:
            os.unlink(temporary, dir_fd=parent_fd)
    return True


def project_path(value):
    project = Path(value).expanduser().absolute()
    if project.is_symlink():
        raise ValueError("choose the existing project directory directly, without a symlink")
    actual = project.resolve(strict=True)
    home = Path.home().resolve()
    config = Path(os.environ.get("CLAUDE_CONFIG_DIR") or home / ".claude").expanduser().resolve()
    if actual in (Path(actual.anchor), home) or any(
        actual == personal or personal in actual.parents
        for personal in (home / ".claude", config)
    ):
        raise ValueError("choose a project directory outside personal Claude settings")
    return project


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", required=True, help="path to the existing project directory")
    args = parser.parse_args()
    try:
        if os.name != "posix":
            raise ValueError("this release requires a POSIX environment such as macOS, Linux or WSL")
        import fcntl

        project = project_path(args.project)
        files = read_install_payload(Path(__file__).resolve().parent)
        with directory(project) as root_fd:
            fcntl.flock(root_fd, fcntl.LOCK_EX)
            missing = [
                (relative, data)
                for relative, data in files.items()
                if not compare_file(root_fd, relative, data)
            ]
            added = sum(add_file(root_fd, relative, data) for relative, data in missing)
    except (OSError, RuntimeError, ValueError) as error:
        print(f"Install failed: {error}", file=sys.stderr)
        return 2

    print(f"FaithHelm in {project} ({added} added, {len(files) - added} already present)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
