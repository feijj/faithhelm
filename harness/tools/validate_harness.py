#!/usr/bin/env python3
"""Check the portable configuration, optional deployed files and task contract."""

import argparse
import json
from pathlib import Path
import re
import sys
import tomllib

from install_project import HARNESS, plan_project
from task_ledger import GateError, validate_contract

SKILLS = {"fei-intent-router", "fei-context-recovery", "fei-orchestrate",
          "fei-verification", "fei-reflect-correct", "fei-evals"}
ROLES = {"evidence_explorer", "execution_worker", "independent_verifier"}
ROLE_FIELDS = {"name", "description", "developer_instructions", "model_reasoning_effort"}


def validate(installed):
    overlay = HARNESS / "overlay"
    skills = overlay / ".agents" / "skills"
    roles = overlay / ".codex" / "agents"
    paths = list(skills.glob("*/SKILL.md"))
    if {path.parent.name for path in paths} != SKILLS:
        raise ValueError("unexpected portable skill inventory")
    for path in paths:
        text = path.read_text(encoding="utf-8")
        metadata = re.match(r"---\nname: ([^\n]+)\ndescription: ([^\n]+)\n---\n", text)
        if not metadata or metadata[1] != path.parent.name or not metadata[2].strip():
            raise ValueError(f"invalid skill metadata: {path}")
    role_paths = list(roles.glob("*.toml"))
    if {path.stem for path in role_paths} != ROLES:
        raise ValueError("unexpected portable role inventory")
    for path in role_paths:
        with path.open("rb") as file:
            config = tomllib.load(file)
        if (config.keys() != ROLE_FIELDS
                or config["name"] != path.stem
                or not all(isinstance(v, str) and v.strip() for v in config.values())):
            raise ValueError(f"invalid role definition: {path}")
    contract = json.loads((HARNESS / "templates" / "TASK_CONTRACT.json").read_text(encoding="utf-8"))
    validate_contract(contract)
    if installed:
        for action, relative, _ in plan_project(HARNESS.parent, HARNESS):
            if relative == Path("AGENTS.md"):
                text = (HARNESS.parent / relative).read_text(encoding="utf-8")
                if "harness/docs/OPERATING_MODEL.md" not in text:
                    raise ValueError("project instructions do not reference the Fei operating model")
            elif action != "MATCH":
                raise ValueError(f"installed file differs from portable copy: {relative}")
    summary = f"STRUCTURAL_ONLY PASS: {len(paths)} skills, {len(role_paths)} roles, 1 contract"
    print(f"{summary}, installed files match" if installed else summary)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed", action="store_true")
    args = parser.parse_args()
    try:
        validate(args.installed)
    except (GateError, OSError, ValueError) as error:
        print(error, file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
