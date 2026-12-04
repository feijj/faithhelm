"""Install a project-local FaithHelm rule and portable runtime from this checkout."""

import argparse
from hashlib import sha256
from pathlib import Path
import sys

from local_files import json_bytes, local_path, write_new


SOURCE = Path(__file__).resolve().parents[1]
RULES = {
    "grok-build": {
        ".cursor/rules/faithhelm.mdc": b"---\nalwaysApply: true\n---\n\n",
        ".grok/rules/faithhelm.md": b"",
    },
    "antigravity": {".agents/rules/faithhelm.md": b"---\ntrigger: always_on\n---\n\n"},
    "claude-code": {".claude/rules/faithhelm.md": b""},
}
FILES = {
    ".faithhelm/faithhelm.py": "scripts/faithhelm.py",
    ".faithhelm/local_files.py": "scripts/local_files.py",
    ".faithhelm/WORKFLOW.md": "docs/PORTABLE_WORKFLOW.md",
    ".faithhelm/CHECKS.md": "docs/PORTABLE_CHECKS.md",
    ".faithhelm/LICENSE": "LICENSE",
}
CHECKER_FILES = ("qualified_numeric.py", "qualified_editorial.py", "qualified_checks.py", "trust_checks.py")
EXAMPLE_FILES = ("receipts.csv", "source.json", "correct.json", "incorrect.json", "prompt.txt", "contract.md", "README.md")


def install(project: Path, client: str, apply: bool) -> None:
    if project.is_symlink() or not project.is_dir():
        raise ValueError("project root must be an existing directory, without a final symlink")
    root = project.resolve(strict=True)
    if root == Path(root.anchor) or root == Path.home().resolve():
        raise ValueError("choose a project directory instead of the filesystem root or your home directory")
    if root == SOURCE or SOURCE in root.parents:
        raise ValueError("choose a project directory separate from the FaithHelm checkout")

    files = {path: (SOURCE / origin).read_bytes() for path, origin in FILES.items()}
    files[".faithhelm/.gitignore"] = b"/tasks/\n/__pycache__/\n"
    checkers = {name: (SOURCE / "harness/tools" / name).read_bytes() for name in CHECKER_FILES}
    files.update({f".faithhelm/{name}": data for name, data in checkers.items()})
    files[".faithhelm/CHECKERS.json"] = json_bytes({name: sha256(data).hexdigest() for name, data in checkers.items()})
    for name in EXAMPLE_FILES:
        example = Path("examples/reconciliation") / name
        files[f".faithhelm/{example.as_posix()}"] = (SOURCE / example).read_bytes()
    rule = (SOURCE / "integrations/portable-rule.md").read_bytes()
    files.update({path: header + rule for path, header in RULES[client].items()})

    targets = []
    for relative, data in files.items():
        path = local_path(root, Path(relative))
        for parent in path.relative_to(root).parents:
            directory = root / parent
            if directory.exists() and not directory.is_dir():
                raise ValueError(f"expected a directory: {directory}")
        exists = path.exists()
        if exists and (not path.is_file() or path.stat().st_size != len(data) or path.read_bytes() != data):
            raise ValueError(f"installation conflict: {path}")
        targets.append((relative, path, data, exists))

    for relative, path, data, exists in targets:
        if apply and not exists:
            write_new(local_path(root, Path(relative)), data, mode=0o644)
        status = "present" if exists else "installed" if apply else "would install"
        print(f"{status} {relative}")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", required=True, type=Path)
    parser.add_argument("--client", required=True, choices=RULES)
    parser.add_argument("--apply", action="store_true", help="write files after checking all destinations")
    args = parser.parse_args()
    try:
        install(args.project_root, args.client, args.apply)
    except (OSError, ValueError) as error:
        print(f"FaithHelm: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
