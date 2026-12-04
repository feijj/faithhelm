"""Local file operations shared by the portable installer and task CLI."""

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


def local_path(root: Path, relative: Path) -> Path:
    """Reject linked paths inside the project before opening a destination."""
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"expected a project-relative path: {relative}")
    current = root
    for part in relative.parts:
        current /= part
        if current.is_symlink():
            raise ValueError(f"refusing symlink: {current}")
    return current


def write_new(path: Path, data: bytes, mode: int = 0o600) -> None:
    """Publish a new regular file without overwriting an existing directory entry."""
    _write(path, data, mode, replace=False)


def write_view(path: Path, data: bytes) -> None:
    """Replace a generated view after the complete new contents are written."""
    _write(path, data, 0o600, replace=True)


def _write(path: Path, data: bytes, mode: int, *, replace: bool) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as staged:
        temporary = Path(staged.name)
        try:
            os.chmod(temporary, mode)
            staged.write(data)
            staged.flush()
            os.fsync(staged.fileno())
            if replace:
                os.replace(temporary, path)
            else:
                os.link(temporary, path)
        finally:
            temporary.unlink(missing_ok=True)


def json_bytes(value: dict) -> bytes:
    return (json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode("utf-8")
