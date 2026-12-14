#!/usr/bin/env python3
"""Plan, install, or roll back the user-level FaithHelm Codex runtime."""

import argparse
from dataclasses import dataclass
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import sys
import tempfile
import tomllib
from typing import Optional
from uuid import uuid4

from install_project import VENDOR, root_model_declaration, superpowers_files
from model_policy import resolve_model

HARNESS = Path(__file__).resolve().parents[1]
RUNTIME = Path("fei-harness")
RECEIPTS = Path("fei-harness-installations")
SKILLS = ("fei-context-recovery", "fei-evals", "fei-intent-router", "fei-orchestrate",
          "fei-reflect-correct", "fei-verification")
SELECTION_POLICY = "docs/SUPERPOWERS_REVIEW.md"
OPERATIONS = (
    "LICENSE", "THIRD_PARTY_NOTICES.md",
    "docs/OPERATING_MODEL.md", "docs/COS_MODEL.md", "docs/SKILL_LIFECYCLE.md",
    "docs/WORK_PACKAGE_BRIEFS.md", "docs/TEAM_ROOM.md", "docs/RELEASE_INVENTORY.md",
    "docs/QUALIFIED_ACCEPTANCE.md", SELECTION_POLICY,
    "templates/FEATURE_MAP.md", "templates/LEARNING_RECORD.md", "templates/SKILL_CANDIDATE.md",
    "templates/TASK_CONTRACT.json", "templates/RELEASE_INVENTORY_TASK_CONTRACT.json",
    "templates/CODE_SQL_TASK_CONTRACT.json", "templates/DATA_RECONCILIATION_TASK_CONTRACT.json",
    "templates/RESEARCH_CLAIMS_TASK_CONTRACT.json", "templates/DOCUMENT_PDF_TASK_CONTRACT.json",
    "templates/VERIFICATION_RECEIPT.md", "templates/WORK_RECEIPT.md",
    "templates/ROUTING_RECEIPT.json", "tools/team_runtime.py", "tools/model_policy.py", "tools/trust_checks.py",
    "tools/qualified_checks.py", "tools/qualified_numeric.py", "tools/qualified_editorial.py", "tools/room_prompt.py",
    "tools/legacy/v1/task_ledger.py", "tools/legacy/v1/trust_checks.py",
    "tools/legacy/v1/team_runtime.py", "tools/legacy/v1/model_policy.py",
)
RUNTIME_README = """# FaithHelm Codex runtime

## Use the installed runtime in a project

Start with the goal and check the result directly for ordinary work. The following commands apply to
full runs selected by the effective instructions. For corrections, return to the original owner when
available. See [corrections and continuity](docs/OPERATING_MODEL.md#corrections-and-continuity).

For a full run, use the [task contract](templates/TASK_CONTRACT.json) to record the user's words, authorized scope, work
packages, and independent acceptance. The COS leads the team under the [model and role policy](docs/COS_MODEL.md).

```sh
fei_runtime="${CODEX_HOME:-$HOME/.codex}/fei-harness"
python3 -B "$fei_runtime/tools/task_ledger.py" --project-root "$PWD" create --spec /path/to/task-contract.json
python3 -B "$fei_runtime/tools/task_ledger.py" --project-root "$PWD" start TASK-ID
python3 -B "$fei_runtime/tools/task_ledger.py" --project-root "$PWD" brief TASK-ID W1
python3 -B "$fei_runtime/tools/task_ledger.py" --project-root "$PWD" dispatch-plan TASK-ID W1 --actor /root
python3 -B "$fei_runtime/tools/task_ledger.py" --project-root "$PWD" room-create TASK-ID --actor /root
python3 -B "$fei_runtime/tools/task_ledger.py" --project-root "$PWD" room-read TASK-ID --actor /root
python3 -B "$fei_runtime/tools/task_ledger.py" --help
```

Use the [brief and routing instructions](docs/WORK_PACKAGE_BRIEFS.md) for actual native dispatch and receipt
validation. See the [team room commands](docs/TEAM_ROOM.md) for registration and event recovery.
The room instructions include structured `question`, `resolve-question`, and `ack-brief` commands.

```sh
python3 -B "$fei_runtime/tools/task_ledger.py" --project-root "$PWD" question TASK-ID W1 \\
  --actor /root/worker --key importer-field-order --payload question.json
python3 -B "$fei_runtime/tools/task_ledger.py" --project-root "$PWD" resolve-question TASK-ID W1 \\
  --actor /root --question-id QUESTION-ID --brief-id CURRENT-BRIEF-ID --payload answer.json
python3 -B "$fei_runtime/tools/task_ledger.py" --project-root "$PWD" ack-brief TASK-ID W1 \\
  --actor /root/worker --brief-id REVISED-BRIEF-ID --note 'Use the importer field order and replay its fixture.'
```

Recover the latest Brief ID with `brief TASK-ID W1`. For revised work, pass it to both `collect` and `review`
with `--brief-id`. Use the revised manifest when creating the verifier dispatch plan.
For a strict contract, `delegate` takes the verified worker route and `review` takes the separate verified
verifier route. Use the actual worker address and native thread ID when delegating.

```sh
python3 -B "$fei_runtime/tools/task_ledger.py" --project-root "$PWD" delegate TASK-ID W1 \\
  --actor /root --worker /root/worker --ref NATIVE-THREAD-ID --routing-id ROUTE-ID
```

Review the complete package before registering its files in one `collect` call, using one `--file` per
artifact, worker receipt, or required run log. Substitute the Brief ID reported by `brief TASK-ID W1`.

```sh
python3 -B "$fei_runtime/tools/task_ledger.py" --project-root "$PWD" collect TASK-ID W1 \\
  --brief-id CURRENT-BRIEF-ID --file /path/to/artifact --file /path/to/worker-receipt
```

After collection, the independent verifier checks the registered artifacts and returns separate proof.

```sh
python3 -B "$fei_runtime/tools/task_ledger.py" --project-root "$PWD" review TASK-ID W1 \\
  --actor /root --reviewer /root/verifier --routing-id VERIFIER-ROUTE-ID --brief-id CURRENT-BRIEF-ID \\
  --verdict PASS --evidence /path/to/independent-proof --level FUNCTIONALLY_VERIFIED
```

Use the same project root through recovery and delivery. With no `--project-root` option the launcher uses
the current Git root or directory. The task ledger lives in `.fei-harness/tasks` for projects without a
portable harness and in `harness/.state/tasks` for projects with one.
Before each COS native message, use `tools/room_prompt.py` to record and retrieve its exact text,
then append the observed native result. Follow [recording COS prompts](docs/TEAM_ROOM.md#record-cos-native-prompts).

Open `TASK-ID/TEAM_CHAT.md` inside that project store. `room-read` returns the absolute `chat_path`
and recovers the file from the room record. See [finding the team chat](docs/TEAM_ROOM.md#find-the-team-chat).

## Apply Trust Engineering

For substantive work, use the standard contract to freeze observable acceptance before editing. Check the
actual entry point, sources, calculations, or rendered artifact as applicable. Collect current independent
proof and confirm the authorized result at its destination. Keep project evidence in the project.

Before creating a fresh matching task, run `qualified-profiles` and use its corresponding registered
[contract and source format](docs/QUALIFIED_ACCEPTANCE.md). Check the user's artifact and acceptance
requirements against the profile's boundary. Use the installed launcher when the local runtime does not
support that profile and project instructions allow it. If neither allowed runtime supports it, record the
blocker. Continue to use the original compatible runtime and store for existing task IDs.

Copy the [release inventory contract](templates/RELEASE_INVENTORY_TASK_CONTRACT.json) into the project and
fill in the user request, actual ZIP digest and observation date, and unique candidate and delivery paths
under the profile's required directories. The installed [inventory procedure](docs/RELEASE_INVENTORY.md) explains
the schema and the check, acceptance, and delivery gates. In its examples use the installed launcher with
`--project-root` before the subcommand. Resolve the template's `harness/docs/RELEASE_INVENTORY.md` reference to
`$fei_runtime/docs/RELEASE_INVENTORY.md` and its `fei-verification` reference to
`$HOME/.agents/skills/fei-verification/SKILL.md` when the project has no local copies. Candidate, source, and
delivery paths remain relative to the target project.

```sh
fei_runtime="${CODEX_HOME:-$HOME/.codex}/fei-harness"
fei_project="$(pwd -P)"  # Run from the actual project root.
python3 -B "$fei_runtime/tools/task_ledger.py" --project-root "$fei_project" create --spec /absolute/path/to/release-contract.json
# Start and route the task, then collect the candidate.
python3 -B "$fei_runtime/tools/task_ledger.py" --project-root "$fei_project" run-check TASK-ID release-inventory --actor /root
# Obtain current independent review before completing the task.
python3 -B "$fei_runtime/tools/task_ledger.py" --project-root "$fei_project" complete TASK-ID --actor /root
python3 -B "$fei_runtime/tools/task_ledger.py" --project-root "$fei_project" deliver TASK-ID --actor /root
python3 -B "$fei_runtime/tools/task_ledger.py" --project-root "$fei_project" audit TASK-ID
```

Open the contracted delivery file and confirm its digest matches the recorded delivery.

## Update the installation

Use `harness/tools/install_global.py` in the distribution source for user-level installation or rollback.
After the Codex model catalog refreshes, preview the installer and rerun it with `--apply` to refresh the
concrete user-level Astra default. Fresh Fei dispatches resolve Sol from the catalog and pass the selected
model explicitly. Project settings and explicit selection can override the global model default. Check actual
runtime metadata for an existing session. Use the [Skill lifecycle](docs/SKILL_LIFECYCLE.md) for reuse candidates.
""".encode("utf-8")
BEGIN = b"<!-- BEGIN FEI COS HARNESS -->"
END = b"<!-- END FEI COS HARNESS -->"
RECEIPT_ID = re.compile(r"[0-9]{8}T[0-9]{12}Z-[a-f0-9]{8}")
LEDGER_LAUNCHER = b'''#!/usr/bin/env python3
"""Use the installed FaithHelm ledger with a store scoped to the current project."""

import argparse
import os
from pathlib import Path
import subprocess
import sys

from _task_ledger import main


def project_root(start):
    try:
        env = {key: value for key, value in os.environ.items()
               if key not in {"GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR"}}
        result = subprocess.run(["git", "rev-parse", "--show-toplevel"], cwd=start,
                                env=env, text=True, capture_output=True)
        if result.returncode == 0:
            root = Path(result.stdout.rstrip("\\r\\n")).resolve()
            if start.is_relative_to(root):
                return root
    except FileNotFoundError:
        pass
    return start


def run():
    parser = argparse.ArgumentParser(description=__doc__, add_help=False, allow_abbrev=False)
    parser.add_argument("--project-root", type=Path, help="project root when different from the current Git root or directory")
    options, ledger_args = parser.parse_known_args()
    names = (argument.partition("=")[0] for argument in ledger_args)
    if any(name.startswith("--") and len(name) > 2 and "--store".startswith(name) for name in names):
        parser.error("--store is determined by the project root in the installed ledger")
    if not ledger_args or ledger_args == ["--help"] or ledger_args == ["-h"]:
        parser.print_help()
        print()
        return main(["--help"])
    project = options.project_root.expanduser().resolve() if options.project_root else project_root(Path.cwd().resolve())
    runtime = Path(__file__).resolve().parents[1]
    if not project.is_dir() or project == runtime.parent or project.is_relative_to(runtime):
        parser.error("select a real project directory with --project-root")
    local = project / "harness/tools/task_ledger.py"
    relative = Path("harness/.state/tasks") if local.is_file() else Path(".fei-harness/tasks")
    store = project
    for part in relative.parts:
        store = store / part
        if store.is_symlink():
            parser.error(f"symlink in project ledger store: {store}")
    return main(["--store", str(store), *ledger_args], project_root=project)


if __name__ == "__main__":
    sys.exit(run())
'''


@dataclass(frozen=True)
class File:
    data: bytes
    mode: int

    @property
    def record(self):
        return {"sha256": hashlib.sha256(self.data).hexdigest(), "mode": self.mode}


@dataclass(frozen=True)
class Change:
    base: str
    path: Path
    before: Optional[File]
    after: File
    action: str


def target(root, relative):
    if relative.is_absolute() or ".." in relative.parts:
        raise ValueError(f"invalid managed path: {relative}")
    if root.is_symlink():
        raise ValueError(f"symlink at {root}")
    path = root
    for component in relative.parts:
        path /= component
        if path.is_symlink():
            raise ValueError(f"symlink at {path}")
    return path


def read_file(path):
    if not path.exists():
        return None
    info = path.stat()
    if not stat.S_ISREG(info.st_mode):
        raise ValueError(f"expected a regular file: {path}")
    return File(path.read_bytes(), stat.S_IMODE(info.st_mode))


def write_file(path, contents, expected):
    if path.is_symlink() or read_file(path) != expected:
        raise ValueError(f"file changed since planning: {path}")
    if contents is None:
        path.unlink()
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    descriptor, staged = tempfile.mkstemp(prefix=".fei-global-", dir=path.parent)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            os.fchmod(stream.fileno(), contents.mode)
            stream.write(contents.data)
            stream.flush()
            os.fsync(stream.fileno())
        if expected is None:
            os.link(staged, path)
        else:
            os.replace(staged, path)
    finally:
        Path(staged).unlink(missing_ok=True)


def model_config(original, model):
    root = tomllib.loads(original.decode("utf-8"))
    if root.get("model") == model:
        return original
    value = json.dumps(model).encode()
    if "model" in root:
        match = root_model_declaration(original)
        result = original[:match.start("value")] + value + original[match.end("value"):]
    else:
        newline = b"\r\n" if b"\r\n" in original else b"\n"
        result = b"model = " + value + newline + original
    if tomllib.loads(result.decode("utf-8")) != {**root, "model": model}:
        raise ValueError("could not preserve existing config while setting the root model")
    return result


def agents_rules(original):
    body = (HARNESS / "GLOBAL_AGENTS.md").read_bytes().strip()
    block = BEGIN + b"\n" + body + b"\n" + END
    if BEGIN not in original and END not in original:
        return original + (b"\n\n" if original else b"") + block + b"\n"
    if original.count(BEGIN) != 1 or original.count(END) != 1 or original.index(BEGIN) > original.index(END):
        raise ValueError("invalid or duplicated Fei managed instructions markers")
    return original[:original.index(BEGIN)] + block + original[original.index(END) + len(END):]


def desired_instructions(codex):
    default = Path("AGENTS.md")
    override_path = Path("AGENTS.override.md")
    override = read_file(target(codex, override_path))
    yield "codex", override_path if override and override.data.strip() else default, None, agents_rules


def desired_files(bases, instructions_only=False):
    codex = bases["codex"]
    if instructions_only:
        yield "codex", RUNTIME / SELECTION_POLICY, (HARNESS / SELECTION_POLICY).read_bytes(), None
        yield from desired_instructions(codex)
        return
    astra = resolve_model("astra", codex_home=codex)
    skills = HARNESS / "overlay/.agents/skills"
    roles = HARNESS / "overlay/.codex/agents"
    role_names = {path.stem for path in roles.glob("*.toml")}
    if role_names != {"execution_worker", "evidence_explorer", "independent_verifier"}:
        raise ValueError("expected the three portable Fei roles")
    for path in sorted(roles.glob("*.toml")):
        data = path.read_bytes()
        config = tomllib.loads(data.decode("utf-8"))
        if config.get("name") != path.stem or "model" in config:
            raise ValueError(f"portable role has an invalid name or a model override: {path.name}")
        yield "codex", Path("agents") / path.name, data, None
    for path in sorted(target(codex, Path("agents")).glob("*.toml")):
        if path.stem in role_names:
            continue
        file = read_file(target(codex, path.relative_to(codex)))
        try:
            name = tomllib.loads(file.data.decode("utf-8")).get("name")
        except (UnicodeDecodeError, tomllib.TOMLDecodeError):
            continue
        if isinstance(name, str) and name in role_names:
            raise ValueError(f"CONFLICT duplicate Fei role name in {path}")
    for name in SKILLS:
        relative = Path(name) / "SKILL.md"
        legacy = target(codex, Path("skills") / relative)
        if legacy.exists():
            raise ValueError(f"CONFLICT duplicate Fei skill path at {legacy}")
        yield "home", Path(".agents/skills") / relative, (skills / relative).read_bytes(), None
    for relative in OPERATIONS:
        yield "codex", RUNTIME / relative, (HARNESS / relative).read_bytes(), None
    for path, relative in superpowers_files(HARNESS):
        yield "codex", RUNTIME / relative, path.read_bytes(), None
    yield "codex", RUNTIME / "README.md", RUNTIME_README, None
    yield "codex", RUNTIME / "tools/_task_ledger.py", (HARNESS / "tools/task_ledger.py").read_bytes(), None
    yield "codex", RUNTIME / "tools/task_ledger.py", LEDGER_LAUNCHER, None
    yield "codex", Path("config.toml"), None, lambda original: model_config(original, astra)
    yield from desired_instructions(codex)


def receipt_manifest(path):
    return json.loads(target(path, Path("manifest.json")).read_bytes())


def last_receipt(root):
    folders = sorted(
        (path for path in root.iterdir() if RECEIPT_ID.fullmatch(path.name)),
        reverse=True,
    ) if root.is_dir() else []
    for folder in folders:
        manifest = receipt_manifest(folder)
        if manifest["state"] != "ROLLED_BACK":
            return folder, manifest
    return None, None


def verify_receipt(bases, manifest):
    if manifest["version"] != 1 or manifest["homes"] != {name: str(path) for name, path in bases.items()}:
        raise ValueError("receipt does not belong to these installation paths")


def installed_records(bases, folder, manifest):
    records = {}
    while manifest:
        verify_receipt(bases, manifest)
        if manifest["state"] != "APPLIED":
            raise ValueError(f"incomplete installation or rollback {folder.name}; run --rollback {folder.name}")
        for entry in manifest["files"]:
            records.setdefault((entry["base"], Path(entry["path"])), entry["installed"])
        previous = manifest["previous"]
        if not previous:
            break
        folder = receipt_path(folder.parent, previous)
        manifest = receipt_manifest(folder)
    return records


def plan(bases, owned, instructions_only=False):
    changes = []
    for base, relative, payload, merge in desired_files(bases, instructions_only):
        path = target(bases[base], relative)
        before = read_file(path)
        if merge:
            payload = merge(before.data if before else b"")
        mode = 0o700 if RUNTIME / VENDOR in relative.parents and payload.startswith(b"#!") else 0o600
        after = File(payload, before.mode if before else mode)
        if before == after:
            action = "MATCH"
        elif before is None:
            action = "ADD"
        elif merge or before.record == owned.get((base, relative)):
            action = "UPDATE"
        else:
            action = "CONFLICT"
        changes.append(Change(base, relative, before, after, action))
    return changes


def print_plan(bases, changes):
    for change in changes:
        path = bases[change.base] / change.path
        print(f"{change.action} {path} sha256={change.after.record['sha256']}",
              file=sys.stderr if change.action == "CONFLICT" else sys.stdout)
    if any(change.action == "CONFLICT" for change in changes):
        raise ValueError("resolve conflicting files before applying")


def update_manifest(folder, manifest, state):
    path = target(folder, Path("manifest.json"))
    data = (json.dumps({**manifest, "state": state}, ensure_ascii=False, indent=2) + "\n").encode()
    write_file(path, File(data, 0o600), read_file(path))


def receipt_path(root, receipt):
    if not isinstance(receipt, str) or not RECEIPT_ID.fullmatch(receipt):
        raise ValueError("invalid installation receipt ID")
    return target(root, Path(receipt))


def apply_plan(bases, root, changes, previous):
    if not changes:
        return
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    folder = receipt_path(root, f"{stamp}-{uuid4().hex[:8]}")
    files = []
    with tempfile.TemporaryDirectory(prefix=".fei-receipt-", dir=root) as scratch:
        staging = Path(scratch) / folder.name
        staging.mkdir(mode=0o700)
        for index, change in enumerate(changes):
            backup = Path("backup") / f"{index:04d}" if change.before else None
            if backup:
                write_file(target(staging, backup), File(change.before.data, 0o600), None)
            files.append({
                "base": change.base, "path": str(change.path),
                "backup": str(backup) if backup else None,
                "before": change.before.record if change.before else None,
                "installed": change.after.record,
            })
        manifest = {"version": 1, "homes": {name: str(path) for name, path in bases.items()},
                    "previous": previous, "files": files}
        update_manifest(staging, manifest, "PREPARED")
        staging.rename(folder)
    print(f"RECEIPT {folder.name} {folder / 'manifest.json'}", flush=True)
    for change in changes:
        path = target(bases[change.base], change.path)
        write_file(path, change.after, change.before)
    update_manifest(folder, manifest, "APPLIED")


def rollback(bases, folder, manifest):
    verify_receipt(bases, manifest)
    if manifest["state"] not in {"PREPARED", "APPLIED", "ROLLING_BACK"}:
        raise ValueError("receipt cannot be rolled back from its current state")
    restores = []
    for entry in manifest["files"]:
        path = target(bases[entry["base"]], Path(entry["path"]))
        current = read_file(path)
        record = current.record if current else None
        if manifest["state"] != "APPLIED" and record == entry["before"]:
            continue
        if record != entry["installed"]:
            raise ValueError(f"file changed since installation: {path}")
        before = None
        if entry["before"]:
            backup = target(folder, Path(entry["backup"]))
            before = File(backup.read_bytes(), entry["before"]["mode"])
            if before.record != entry["before"]:
                raise ValueError(f"backup changed since installation: {backup}")
        restores.append((path, before, current))
    update_manifest(folder, manifest, "ROLLING_BACK")
    for path, before, current in reversed(restores):
        write_file(path, before, current)
    update_manifest(folder, manifest, "ROLLED_BACK")
    print(f"ROLLED_BACK {folder.name}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, help="override the user home")
    parser.add_argument("--codex-home", type=Path, help="override CODEX_HOME")
    parser.add_argument("--instructions-only", action="store_true",
                        help="sync the managed Fei instructions and selection policy only")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--apply", action="store_true", help="apply the proposed installation")
    modes.add_argument("--rollback", metavar="RECEIPT", help="restore the latest active receipt")
    args = parser.parse_args()
    if args.instructions_only and args.rollback:
        parser.error("--rollback uses the exact files from the receipt")
    home = Path(os.path.abspath((args.home or Path.home()).expanduser()))
    configured = None if args.home else os.environ.get("CODEX_HOME")
    codex = Path(os.path.abspath((args.codex_home or (Path(configured) if configured else home / ".codex")).expanduser()))
    bases = {"home": home, "codex": codex}
    try:
        root = target(codex, RECEIPTS)
        if not args.apply and not args.rollback:
            folder, manifest = last_receipt(root)
            print_plan(bases, plan(bases, installed_records(bases, folder, manifest), args.instructions_only))
            return 0

        if args.apply and not root.exists():
            changes = plan(bases, {}, args.instructions_only)
            if any(change.action == "CONFLICT" for change in changes):
                print_plan(bases, changes)
        if args.rollback and not root.is_dir():
            raise ValueError("no installation receipts found")
        root.mkdir(mode=0o700, parents=True, exist_ok=True)
        with target(root, Path(".lock")).open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            folder, manifest = last_receipt(root)
            if args.rollback:
                requested = receipt_path(root, args.rollback)
                if folder != requested:
                    raise ValueError("rollback requires the latest active receipt")
                rollback(bases, folder, manifest)
            else:
                changes = plan(bases, installed_records(bases, folder, manifest), args.instructions_only)
                print_plan(bases, changes)
                apply_plan(bases, root, [change for change in changes if change.action != "MATCH"],
                           folder.name if folder else None)
    except (OSError, UnicodeError, ValueError, KeyError, TypeError) as error:
        print(f"GLOBAL INSTALL REJECTED: {error}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
