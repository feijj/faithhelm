#!/usr/bin/env python3
"""Check model-visible guidance through the installed Codex CLI without a model request."""

import argparse
import json
from pathlib import Path
import queue
import subprocess
import sys
import threading

SKILLS = (
    "fei-intent-router", "fei-context-recovery", "fei-orchestrate",
    "fei-verification", "fei-reflect-correct", "fei-evals",
)


def skill_catalog(project):
    with subprocess.Popen(
        ["codex", "app-server"],
        cwd=project, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True,
    ) as server:
        responses = queue.Queue()

        def read_responses():
            for line in server.stdout:
                responses.put(json.loads(line))
            responses.put(None)

        reader = threading.Thread(target=read_responses, daemon=True)
        reader.start()

        def send(method, params=None, request_id=None):
            request = {"method": method}
            if params is not None:
                request["params"] = params
            if request_id is not None:
                request["id"] = request_id
            server.stdin.write(json.dumps(request) + "\n")
            server.stdin.flush()

        def receive(request_id):
            while True:
                message = responses.get(timeout=20)
                if message is None:
                    raise RuntimeError("Codex app-server closed the connection")
                if message.get("id") == request_id:
                    if "error" in message:
                        raise RuntimeError(message["error"])
                    return message["result"]

        try:
            send("initialize", {"clientInfo": {"name": "faithhelm_discovery_probe", "version": "1.0"}}, 1)
            receive(1)
            send("initialized")
            send("skills/list", {"cwds": [str(project)], "forceReload": True}, 2)
            return receive(2)["data"][0]
        finally:
            if server.poll() is None:
                server.terminate()
            server.wait(timeout=5)
            reader.join(timeout=2)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project-root", type=Path, default=Path(__file__).resolve().parents[2])
    parser.add_argument("--expect-passive-superpowers", action="store_true",
                        help="also require COS selection guidance and no discovered Superpowers skills")
    arguments = parser.parse_args()
    project = arguments.project_root.resolve(strict=True)
    command = [
        "codex", "debug", "prompt-input",
        "Check FaithHelm configuration discovery.",
    ]
    process = subprocess.run(command, cwd=project, capture_output=True, text=True)
    if process.returncode:
        print(process.stderr, file=sys.stderr, end="")
        return process.returncode
    encoded = json.dumps(json.loads(process.stdout), ensure_ascii=False)
    instructions = "docs/OPERATING_MODEL.md" in encoded
    selection_policy = any(rule in encoded for rule in (
        "Only the COS may select an optional Superpowers method",
        "Superpowers methods require COS selection for a specific package.",
    ))
    bootstrap = "You have superpowers" in encoded or "<EXTREMELY_IMPORTANT>" in encoded
    catalog = skill_catalog(project)
    references = {
        name: [
            skill["path"] for skill in catalog["skills"]
            if skill["name"] == name and skill.get("enabled", True)
            and Path(skill["path"]).resolve() in {
                root / ".agents" / "skills" / name / "SKILL.md"
                for root in (project, Path.home().resolve())
            }
        ]
        for name in SKILLS
    }
    superpowers = [
        {"name": skill["name"], "path": skill["path"], "enabled": skill.get("enabled", True)}
        for skill in catalog["skills"]
        if "superpowers" in str(skill["path"]).lower()
        or (project / "harness/vendor/superpowers/skills" / skill["name"] / "SKILL.md").is_file()
    ]
    errors = len(catalog.get("errors", []))
    print(json.dumps({"project": str(project), "fei_instructions": instructions,
                      "selection_policy_in_prompt": selection_policy, "bootstrap_in_prompt": bootstrap,
                      "native_skill_paths": references, "superpowers_skills": superpowers,
                      "catalog_error_count": errors}, indent=2))
    passive = selection_policy and not bootstrap and not superpowers
    required = instructions and all(references.values()) and not errors
    return 0 if required and (passive or not arguments.expect_passive_superpowers) else 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (OSError, ValueError, KeyError, RuntimeError, queue.Empty) as error:
        print(f"Codex discovery probe failed: {error}", file=sys.stderr)
        sys.exit(2)
