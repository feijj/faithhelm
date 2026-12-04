#!/usr/bin/env python3
"""Inspect or install the FaithHelm Codex project runtime, skills and roles."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile

HARNESS = Path(__file__).resolve().parents[1]
RUNTIME_PATHS = (
    ".gitignore", "GLOBAL_AGENTS.md", "LICENSE", "README.md", "THIRD_PARTY_NOTICES.md",
    "docs/CODEX_NATIVE_MAPPING.md", "docs/COS_MODEL.md", "docs/FEATURE_MAP.md",
    "docs/OPERATING_MODEL.md", "docs/QUALIFIED_ACCEPTANCE.md", "docs/RELEASE_INVENTORY.md",
    "docs/SKILL_LIFECYCLE.md", "docs/SUPERPOWERS_REVIEW.md", "docs/TEAM_ROOM.md",
    "docs/WORK_PACKAGE_BRIEFS.md", "evals/BEHAVIOR_CASES.md",
    "templates/CODE_SQL_TASK_CONTRACT.json", "templates/DATA_RECONCILIATION_TASK_CONTRACT.json",
    "templates/DOCUMENT_PDF_TASK_CONTRACT.json", "templates/FEATURE_MAP.md",
    "templates/LEARNING_RECORD.md", "templates/PHASE_CONTRACT.md", "templates/PROJECT_CHARTER.md",
    "templates/RELEASE_INVENTORY_TASK_CONTRACT.json", "templates/RESEARCH_CLAIMS_TASK_CONTRACT.json",
    "templates/ROUTING_RECEIPT.json", "templates/SKILL_CANDIDATE.md", "templates/TASK_CONTRACT.json",
    "templates/VERIFICATION_RECEIPT.md", "templates/WORK_RECEIPT.md",
    "tools/install_global.py", "tools/install_project.py", "tools/model_policy.py",
    "tools/probe_codex.py", "tools/qualified_checks.py",
    "tools/qualified_editorial.py", "tools/qualified_numeric.py", "tools/room_prompt.py",
    "tools/smoke_test.py", "tools/task_ledger.py", "tools/team_runtime.py",
    "tools/trust_checks.py", "tools/validate_harness.py",
    "tools/legacy/v1/model_policy.py", "tools/legacy/v1/task_ledger.py",
    "tools/legacy/v1/team_runtime.py", "tools/legacy/v1/trust_checks.py",
)
VENDOR = Path("vendor/superpowers")
FEI_HEADING = re.compile(rb"^## Fei Codex Harness[ \t]*\r?$", re.MULTILINE)
SECTION_HEADING = re.compile(rb"^#{1,2}[ \t]", re.MULTILINE)
MODEL_LINE = re.compile(
    rb"^(?P<indent>[ \t]*)model[ \t]*=[ \t]*(?P<value>\"(?:[^\"\\\r\n]|\\.)*\"|'[^'\r\n]*')"
    rb"[ \t]*(?P<comment>#[^\r\n]*)?(?P<newline>\r?\n|$)",
    re.MULTILINE,
)


def installation_files(harness):
    overlay = harness / "overlay"
    if harness.name != "harness":
        raise ValueError("place the portable directory at <project>/harness")
    files = [*overlay.glob(".agents/skills/fei-*/SKILL.md"),
             *overlay.glob(".codex/agents/*.toml"), overlay / "AGENTS.md"]
    return [(src, src.relative_to(overlay)) for src in sorted(files)]


def target_file(project, relative):
    """Reject symlinks anywhere under the destination project."""
    dest = project
    for index, part in enumerate(relative.parts):
        dest = dest / part
        if dest.is_symlink():
            raise ValueError(f"symlink at {dest}")
        if index < len(relative.parts) - 1 and dest.exists() and not dest.is_dir():
            raise ValueError(f"expected a directory: {dest}")
    return dest


def sha256(data):
    return hashlib.sha256(data).hexdigest() if data is not None else None


def section_bounds(data):
    matches = list(FEI_HEADING.finditer(data))
    if len(matches) > 1:
        raise ValueError("multiple Fei sections in project instructions")
    if not matches:
        return None
    heading = matches[0]
    next_heading = SECTION_HEADING.search(data, heading.end())
    end = next_heading.start() if next_heading else len(data)
    body = data[heading.start():end].rstrip(b" \t\r\n")
    return heading.start(), heading.start() + len(body)


def merge_project_agents(original, source):
    source_bounds = section_bounds(source)
    if source_bounds is None:
        raise ValueError("overlay AGENTS.md has no Fei section")
    section = source[slice(*source_bounds)]
    if original is None:
        return source
    bounds = section_bounds(original)
    if bounds is None:
        separator = b"" if not original or original.endswith(b"\n\n") else b"\n" if original.endswith(b"\n") else b"\n\n"
        return original + separator + section + b"\n"
    lo, hi = bounds
    return original[:lo] + section + original[hi:]


def read_destination(path):
    if path.exists() and not path.is_file():
        raise ValueError(f"expected regular project file: {path}")
    return path.read_bytes() if path.exists() else None


def root_model_declaration(original):
    first_table = re.search(rb"^[ \t]*\[", original, re.MULTILINE)
    header = original[:first_table.start()] if first_table else original
    match = MODEL_LINE.search(header)
    if match is None:
        raise ValueError("existing root model uses an unsupported TOML declaration")
    return match


def without_root_model(original):
    if original is None:
        return None
    try:
        import tomllib
    except ModuleNotFoundError as error:
        raise ValueError("--inherit-global-model requires Python 3.11+ for TOML parsing") from error

    config = tomllib.loads(original.decode("utf-8"))
    if "model" not in config:
        return original
    match = root_model_declaration(original)
    comment = match['comment']
    replacement = match['indent'] + comment + match['newline'] if comment is not None else b""
    after = original[:match.start()] + replacement + original[match.end():]
    del config["model"]
    if tomllib.loads(after.decode("utf-8")) != config:
        raise ValueError("could not preserve existing project config while removing the root model")
    return after


def reviewed_project_plan(project, harness, keep_project_instructions=False, inherit_global_model=False):
    records = {}
    files = {}
    for source, relative in installation_files(harness):
        if keep_project_instructions and relative == Path("AGENTS.md"):
            continue
        dest = target_file(project, relative)
        before = read_destination(dest)
        contents = source.read_bytes()
        after = merge_project_agents(before, contents) if relative == Path("AGENTS.md") else contents
        records[str(relative)] = {"before": sha256(before), "source": sha256(contents), "after": sha256(after)}
        files[str(relative)] = (before, after)
    if inherit_global_model:
        relative = Path(".codex/config.toml")
        before = read_destination(target_file(project, relative))
        after = without_root_model(before)
        records[str(relative)] = {"before": sha256(before), "source": None, "after": sha256(after)}
        files[str(relative)] = (before, after)
    manifest = {"project": str(project), "keep_project_instructions": keep_project_instructions,
                "inherit_global_model": inherit_global_model, "files": records}
    return manifest, files


def staged_update(dest, expected, after, mode):
    dest.parent.mkdir(parents=True, exist_ok=True)
    descriptor, staging = tempfile.mkstemp(prefix=".fei-project-", dir=dest.parent)
    try:
        with os.fdopen(descriptor, "wb") as file:
            os.fchmod(file.fileno(), mode)
            file.write(after)
            file.flush()
            os.fsync(file.fileno())
        if dest.is_symlink() or read_destination(dest) != expected:
            raise ValueError(f"project file changed since planning: {dest}")
        if expected is None:
            os.link(staging, dest)
        else:
            os.replace(staging, dest)
    finally:
        Path(staging).unlink(missing_ok=True)


def sync_reviewed(project, harness, manifest, apply):
    keep_project_instructions = manifest.get("keep_project_instructions", False)
    if not isinstance(keep_project_instructions, bool):
        raise ValueError("reviewed manifest must declare whether to retain project instructions")
    inherit_global_model = manifest.get("inherit_global_model", False)
    if not isinstance(inherit_global_model, bool):
        raise ValueError("reviewed manifest must declare whether to inherit the global model")
    actual, files = reviewed_project_plan(project, harness, keep_project_instructions, inherit_global_model)
    reviewed = manifest.get("files", {})
    if manifest.get("project") != str(project) or actual["files"].keys() != reviewed.keys():
        raise ValueError("reviewed manifest does not match the managed project and paths")
    for name, current in actual["files"].items():
        expected = reviewed[name]
        if (current["source"] != expected["source"] or current["after"] != expected["after"]
                or current["before"] not in (expected["before"], expected["after"])):
            raise ValueError(f"project baseline or exact source differs from review: {name}")
    changed = [name for name, (before, after) in files.items() if before != after]
    manifest_data = json.dumps(manifest, sort_keys=True, indent=2).encode() + b"\n"
    backup = Path("harness/.state/project-installations") / sha256(manifest_data)[:20]
    if apply and changed:
        for name in changed:
            before, _ = files[name]
            saved = target_file(project, backup / name)
            if before is not None:
                dest = target_file(project, Path(name))
                if not saved.exists():
                    staged_update(saved, None, before, stat.S_IMODE(dest.stat().st_mode))
                elif read_destination(saved) != before:
                    raise ValueError(f"existing backup differs from the reviewed baseline: {saved}")
        manifest_dest = target_file(project, backup / "manifest.json")
        if not manifest_dest.exists():
            staged_update(manifest_dest, None, manifest_data, 0o600)
        elif read_destination(manifest_dest) != manifest_data:
            raise ValueError("project installation backup has a different manifest")
        for name in changed:
            before, after = files[name]
            dest = target_file(project, Path(name))
            mode = 0o644 if before is None else stat.S_IMODE(dest.stat().st_mode)
            staged_update(dest, before, after, mode)
    return {"backup": str(project / backup), "updated" if apply else "would_update": changed}


def superpowers_files(harness):
    sums = VENDOR / "SHA256SUMS"
    manifest = target_file(harness, sums).read_text(encoding="ascii")
    files = set()
    for line in manifest.splitlines():
        digest, separator, name = line.partition("  ")
        path = Path(name)
        allowed = path == Path("LICENSE") or (len(path.parts) >= 3 and path.parts[0] == "skills")
        if (not separator or not re.fullmatch(r"[a-f0-9]{64}", digest) or not allowed
                or path.as_posix() != name or ".." in path.parts or path in files):
            raise ValueError("invalid Superpowers checksum manifest")
        files.add(path)
        source = target_file(harness, VENDOR / path)
        if sha256(read_destination(source)) != digest:
            raise ValueError(f"Superpowers checksum mismatch: {path}")
        yield source, VENDOR / path
    if Path("LICENSE") not in files or not any(path.match("skills/*/SKILL.md") for path in files):
        raise ValueError("incomplete Superpowers checksum manifest")
    for relative in (sums, VENDOR / "UPSTREAM.md"):
        yield target_file(harness, relative), relative


def source_runtime_files(harness):
    for name in RUNTIME_PATHS:
        relative = Path(name)
        yield target_file(harness, relative), Path("harness") / relative
    for source, relative in installation_files(harness):
        yield source, Path("harness/overlay") / relative
    for source, relative in superpowers_files(harness):
        yield source, Path("harness") / relative


def plan_project(project, harness, with_runtime=False):
    actions = []
    sources = installation_files(harness)
    if with_runtime:
        sources = [*source_runtime_files(harness), *sources]
    for source, relative in sources:
        if source.is_symlink():
            raise ValueError(f"symlink at {source}")
        dest = target_file(project, relative)
        expected = source.read_bytes()
        if dest.exists():
            if dest.is_file() and dest.read_bytes() == expected:
                action = "MATCH"
            else:
                action = "MERGE_AGENTS" if relative == Path("AGENTS.md") else "CONFLICT"
        else:
            action = "ADD"
        actions.append((action, relative, expected))
    return actions


def install_project(project, harness, apply, with_runtime=False):
    actions = plan_project(project, harness, with_runtime)
    for action, relative, _ in actions:
        print(action, relative)
    if any(action == "CONFLICT" for action, _, _ in actions):
        print("Resolve existing project file conflicts before installing.", file=sys.stderr)
        return 2
    if not apply:
        return 0
    for action, relative, expected in actions:
        if action != "ADD":
            continue
        mode = 0o755 if Path("harness") / VENDOR in relative.parents and expected.startswith(b"#!") else 0o644
        staged_update(target_file(project, relative), None, expected, mode)
    if any(action == "MERGE_AGENTS" for action, _, _ in actions):
        print("Existing AGENTS.md preserved. Manually merge the Fei section from harness/overlay/AGENTS.md.")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="write missing files or apply a reviewed sync manifest")
    parser.add_argument("--project-root", type=Path, default=HARNESS.parent, help="project with a portable harness directory")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--with-runtime", action="store_true",
                       help="install the portable runtime from this checkout in the target project")
    modes.add_argument("--plan-sync", action="store_true", help="print a read-only exact-source project sync manifest")
    modes.add_argument("--sync-manifest", type=Path, help="use the reviewed sync manifest and retain its project backup")
    parser.add_argument("--keep-project-instructions", action="store_true",
                        help="leave custom AGENTS.md untouched in the reviewed sync plan")
    parser.add_argument("--inherit-global-model", action="store_true",
                        help="include removal of the project model override in the reviewed sync plan")
    args = parser.parse_args()
    try:
        if args.with_runtime and args.project_root.is_symlink():
            raise ValueError("choose the existing project directory directly, without a symlink")
        project = args.project_root.expanduser().resolve()
        harness = project / "harness"
        if args.keep_project_instructions and not args.plan_sync:
            parser.error("--keep-project-instructions requires --plan-sync")
        if args.inherit_global_model and not args.plan_sync:
            parser.error("--inherit-global-model requires --plan-sync")
        if args.with_runtime:
            user_home = Path.home().resolve()
            codex_home = Path(os.environ.get("CODEX_HOME") or user_home / ".codex").expanduser().resolve()
            if (not project.is_dir() or project in (user_home, Path(project.anchor))
                    or project == codex_home or codex_home in project.parents):
                raise ValueError("choose an existing project outside personal Codex settings")
            return install_project(project, HARNESS, args.apply, with_runtime=True)
        if args.plan_sync:
            if args.apply:
                parser.error("--plan-sync is read-only")
            manifest, _ = reviewed_project_plan(project, harness, args.keep_project_instructions,
                                                args.inherit_global_model)
            print(json.dumps(manifest, indent=2))
        elif args.sync_manifest:
            manifest = json.loads(args.sync_manifest.read_text(encoding="utf-8"))
            print(json.dumps(sync_reviewed(project, harness, manifest, args.apply), indent=2))
        else:
            return install_project(project, harness, args.apply)
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
        print(error, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
