#!/usr/bin/env python3
"""Build the standalone FaithHelm distribution for Claude Code."""

import argparse
import os
from pathlib import Path
import runpy
import stat
import sys
import tempfile
import zipfile


REPOSITORY = Path(__file__).resolve().parents[2]
PORT = REPOSITORY / "harness" / "ports" / "claude-code"
ARCHIVE_NAME = "faithhelm-claude-code"
DEFAULT_OUTPUT = REPOSITORY / "artifacts" / f"{ARCHIVE_NAME}.zip"


def build(output):
    installer = PORT / "install.py"
    if PORT.is_symlink() or installer.is_symlink() or not installer.is_file():
        raise ValueError("expected a regular Claude Code port and installer")
    release = runpy.run_path(str(installer))
    files = release["read_install_payload"](PORT)
    with release["directory"](PORT) as source_fd:
        files.update(release["read_payload"](source_fd, ("README.md", "install.py")))

    output.parent.mkdir(parents=True, exist_ok=True)
    descriptor, temporary = tempfile.mkstemp(prefix=".fei-release-", dir=output.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream, zipfile.ZipFile(stream, "w") as archive:
            for relative, data in sorted(files.items()):
                member = zipfile.ZipInfo(f"{ARCHIVE_NAME}/{relative.as_posix()}", (1980, 1, 1, 0, 0, 0))
                member.create_system = 3
                member.external_attr = (stat.S_IFREG | release["payload_mode"](relative, data)) << 16
                archive.writestr(member, data)
            os.fchmod(stream.fileno(), 0o644)
        os.replace(temporary, output)
    finally:
        Path(temporary).unlink(missing_ok=True)
    return len(files)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT, help="destination ZIP path")
    args = parser.parse_args()
    try:
        output = args.output.expanduser().absolute()
        if output.suffix.lower() != ".zip" or output.is_symlink():
            raise ValueError("choose a .zip output path without a symlink")
        count = build(output)
    except (OSError, RuntimeError, ValueError) as error:
        print(f"Packaging failed: {error}", file=sys.stderr)
        return 2

    print(f"Wrote {count} release files to {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
