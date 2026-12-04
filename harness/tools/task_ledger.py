#!/usr/bin/env python3
"""Persist task contracts and enforce local acceptance transitions."""

from __future__ import annotations

import argparse
from datetime import date, datetime, timezone
import fcntl
from functools import wraps
import hashlib
import json
import os
from pathlib import Path
import posixpath
import re
import subprocess
import sys
import tempfile
from unicodedata import normalize
from uuid import uuid4

import model_policy
import team_runtime
from model_policy import ModelPolicyError, model_family, resolve_models
from team_runtime import (
    FEI_ROLES, ROOM_KINDS, GateError, brief_sections, fields_match, nonblank,
    registered_actor, render_team_chat, require, validate_brief, validate_dependencies,
    validate_question, validate_resolution, validate_route_evidence,
)

TASK_ID = re.compile(r"TASK-[A-F0-9]{10}")
PACKAGE_ID = re.compile(r"W[1-9][0-9]*")
LEVELS = ("STRUCTURAL_ONLY", "FUNCTIONALLY_VERIFIED", "SOURCE_VERIFIED", "INCONCLUSIVE")
VERDICTS = ("PASS", "FAIL", "INCONCLUSIVE")
TERMINAL = {"COMPLETED", "DELIVERED", "FAILED", "INCONCLUSIVE"}
ACTIVE = {"RUNNING", "DELEGATED", "COLLECTED", "VERIFYING"}
DEFAULT_WORKER_ROLE = "execution_worker"
ARCHIVE_OUTPUTS = ("harness/evidence/release-inventory/candidates", "artifacts/release-inventory")
LEGACY_OUTPUTS = ("harness/evidence/trust-pilot/candidates", "artifacts/trust-pilot")
QUALIFIED_OUTPUTS = ("harness/evidence/four-gates/inputs", "harness/evidence/four-gates/candidates",
                     "artifacts/four-gates")
RESERVED_TRUST_OUTPUTS = ARCHIVE_OUTPUTS + LEGACY_OUTPUTS + QUALIFIED_OUTPUTS


def digest(data):
    canonical = json.dumps(data, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode()).hexdigest()


def timestamp():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def atomic_write(path, contents):
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as file:
        staged = Path(file.name)
        try:
            file.write(contents)
            file.flush()
            os.fsync(file.fileno())
            os.replace(staged, path)
        finally:
            staged.unlink(missing_ok=True)


def file_record(filepath):
    path = Path(os.path.abspath(filepath))
    resolved = path.resolve()
    require(path.is_file(), f"expected a regular file: {path}")
    checksum = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(65536), b""):
            checksum.update(chunk)
            size += len(chunk)
    require(size > 0, f"expected a nonempty file: {path}")
    return {"path": str(path), "resolved_path": str(resolved), "sha256": checksum.hexdigest(), "bytes": size}


def current(record):
    try:
        return record == file_record(record["path"])
    except (OSError, GateError):
        return False


def require_separate(proof, artifacts):
    require(all(proof["resolved_path"] != artifact["resolved_path"] and proof["sha256"] != artifact["sha256"]
                for artifact in artifacts), "independent evidence must differ from contributing artifacts")


def satisfies(actual, required):
    return actual != "INCONCLUSIVE" and (actual == required or required == "STRUCTURAL_ONLY")


def trust_driver(profile=None):
    # Keep historical ledger reads available if a deployment lacks the optional pilot driver.
    try:
        if profile is not None and profile["version"] == 2:
            import qualified_checks
            return qualified_checks
        import trust_checks
    except ImportError as error:
        raise GateError("registered check driver is unavailable; restore the matching runtime") from error
    return trust_checks


def output_path_parts(path):
    """Lexically normalize output declarations without resolving user paths or links."""
    normalized = normalize("NFC", posixpath.normpath(path)).casefold()
    return tuple(part for part in normalized.split("/") if part not in {"", "."})


def validate_trust_output_scope(spec, project_root):
    outputs = {path.strip() for work in spec["work_packages"] for path in work.get("deliverables", [])}
    outputs |= {output["artifact"].strip() for work in spec["work_packages"]
                for output in work.get("brief_plan", {}).get("outputs", [])}
    prefixes = [output_path_parts(posixpath.join(project_root, directory)) for directory in RESERVED_TRUST_OUTPUTS]
    reserved = set()
    for path in outputs:
        parts = output_path_parts(posixpath.join(project_root, path))
        if any(parts[:len(prefix)] == prefix for prefix in prefixes):
            reserved.add(path)
    if "trust" not in spec:
        require(not reserved, "reserved outputs require the registered trust profile")
        return
    profile = spec["trust"]
    require(all(path == posixpath.normpath(path) and not path.startswith(("/", "../"))
                and path not in {".", ".."} and "\\" not in path and ":" not in path
                for work in spec["work_packages"] for path in work["deliverables"]),
            "trust work-package deliverables must be canonical project-relative file paths")
    require(any(profile["artifact"] in work["deliverables"] for work in spec["work_packages"]),
            "checked artifact must be declared as a work-package deliverable")
    allowed = {profile["artifact"], profile["delivery"]} if profile["version"] == 1 else {profile["artifact"]}
    require(reserved <= allowed,
            "reserved outputs must match the frozen trust paths")


def iso_date(value):
    try:
        return date.fromisoformat(value).isoformat() == value
    except (TypeError, ValueError):
        return False


def trust_source_fact(spec):
    subject = "release ZIP" if spec["trust"]["version"] == 1 else "source"
    facts = [item for item in spec.get("context", []) if isinstance(item, dict) and item.get("status") == "FACT"
             and item.get("source") == spec["trust"]["input"]]
    require(len(facts) == 1, f"trust requires one versioned source FACT for the {subject}")
    fact = facts[0]
    require(nonblank(fact.get("scope")) and iso_date(fact.get("observed_at"))
            and isinstance(fact.get("sha256"), str) and re.fullmatch(r"[a-f0-9]{64}", fact["sha256"]),
            f"{subject} FACT requires a scope, observation date and lowercase SHA-256")
    return fact


def validate_trust(spec):
    profile = spec["trust"]
    require(fields_match(profile, {"version", "task_class", "risk", "required_checks",
                                   "input", "artifact", "delivery", "budget"}),
            "trust requires the full registered release-inventory profile or version 2 acceptance profile")
    require(type(profile["version"]) is int and profile["version"] in {1, 2} and profile["risk"] == "L1",
            "only the L1 registered trust profiles are qualified")
    require(spec.get("team_protocol") == 2, "trust requires strict native team routing")
    require(not spec.get("approval_gates"),
            "approval-gated or external actions require a qualified authorization adapter")
    budget = profile["budget"]
    require(fields_match(budget, {"max_attempts", "timeout_seconds"})
            and type(budget["max_attempts"]) is int and 1 <= budget["max_attempts"] <= 10
            and type(budget["timeout_seconds"]) is int and 1 <= budget["timeout_seconds"] <= 60,
            "trust budget requires 1–10 attempts and a 1–60 second check timeout")
    driver = trust_driver(profile)
    check_id = profile["task_class"]
    require(isinstance(check_id, str), "trust task_class must name a registered check")
    if profile["version"] == 1:
        require(check_id == driver.CHECK_ID, "only the L1 release-inventory task class is qualified in version 1")
        level = "FUNCTIONALLY_VERIFIED"
        paths = ()
    else:
        require(check_id in driver.PROFILES, "trust task_class is not registered")
        level = driver.PROFILES[check_id][2]
        paths = (check_id,)
    require(all(work.get("required_level") == level for work in spec["work_packages"]),
            f"{check_id} requires {level} independent verification")
    require(profile["required_checks"] == [check_id], f"{check_id} requires the registered {check_id} check")
    try:
        driver.validate_paths(*paths, profile["input"], profile["artifact"], profile["delivery"])
    except driver.TrustError as error:
        raise GateError(str(error)) from error
    trust_source_fact(spec)
    for item in spec.get("context", []):
        if isinstance(item, dict) and item.get("status") == "DECISION":
            require(all(nonblank(item.get(key)) for key in ("source", "scope", "decision_maker"))
                    and iso_date(item.get("effective_date"))
                    and (item.get("supersedes") is None or nonblank(item["supersedes"])),
                    "trust DECISION requires source, scope, attribution and effective date")


def validate_contract(spec, *, project_root=None):
    require(isinstance(spec, dict), "contract must be an object")
    for key in ("objective", "scope_lock"):
        require(nonblank(spec.get(key)), f"contract requires nonempty {key}")
    cos = "orchestrator" in spec
    strict_team = spec.get("team_protocol") == 2
    require("team_protocol" not in spec or (type(spec["team_protocol"]) is int and strict_team and cos),
            "team_protocol must be 2 and requires an orchestrator")
    if cos:
        require(nonblank(spec["orchestrator"]), "orchestrator must be nonempty text")
    if cos or "original_request" in spec:
        require(nonblank(spec.get("original_request")), "original_request must be nonempty text")
    if "scope_change" in spec:
        change = spec["scope_change"]
        require(strict_team and fields_match(change, {"parent_task_id", "authorization_ref", "summary"})
                and all(map(nonblank, change.values())) and TASK_ID.fullmatch(change["parent_task_id"]),
                "scope_change requires a task ID, user authorization reference, and change summary")
    criteria = spec.get("acceptance_criteria")
    require(isinstance(criteria, list) and criteria and all(map(nonblank, criteria)),
            "contract requires acceptance_criteria as a nonempty text list")
    gates = spec.get("approval_gates", [])
    require(isinstance(gates, list) and all(map(nonblank, gates)) and len(gates) == len(set(gates)),
            "approval_gates must be a list of unique names")
    for key in ("context", "tools", "risks"):
        require(isinstance(spec.get(key, []), list), f"{key} must be a list")
    packages = spec.get("work_packages")
    require(isinstance(packages, list) and packages, "contract requires work packages")
    ids = set()
    for package in packages:
        require(isinstance(package, dict) and nonblank(package.get("id"))
                and bool(PACKAGE_ID.fullmatch(package["id"])) and nonblank(package.get("goal")),
                "each package requires a W1-style id and a goal")
        require(package["id"] not in ids, "duplicate work package id")
        ids.add(package["id"])
        require(package.get("required_level", LEVELS[0]) in LEVELS[:3], "invalid required_level")
        for key in ("acceptance", "ownership", "deliverables"):
            values = package.get(key, [])
            require(isinstance(values, list) and all(map(nonblank, values)),
                    f"package {key} must be a text list")
            require(not cos or values, f"COS package requires nonempty {key}")
        for key in ("role", "model"):
            if key in package:
                require(nonblank(package[key]), f"package {key} must be nonempty text")
        if strict_team:
            require(package.get("role", DEFAULT_WORKER_ROLE) in FEI_ROLES - {"independent_verifier"},
                    "team package requires an implementation or investigation role")
            require("model" not in package or model_family(package["model"]) == "sol",
                    "team package model must belong to the Sol family")
            require("brief_plan" in package, "team package requires brief_plan")
        if "brief_plan" in package:
            validate_brief(package["brief_plan"])
    validate_dependencies(packages)
    if "trust" in spec:
        validate_trust(spec)
    validate_trust_output_scope(spec, project_root or Path(__file__).resolve().parents[2])


def catalog_models(*families):
    try:
        return resolve_models(*families)
    except ModelPolicyError as error:
        raise GateError(str(error)) from error


def legacy_ledger(task):
    """Select the actual preserved program when a v1 task pins its exact bytes."""
    runtime = task.get("trust_runtime")
    if not runtime or task["trust"]["version"] != 1:
        return None
    files = {
        "ledger_sha256": "task_ledger.py", "driver_sha256": "trust_checks.py",
        "team_runtime_sha256": "team_runtime.py", "model_policy_sha256": "model_policy.py",
    }
    directory = Path(__file__).resolve().parent / "legacy" / "v1"
    path = directory / files["ledger_sha256"]
    if not path.is_file() or file_record(path)["sha256"] != runtime["ledger_sha256"]:
        return None
    require(all(file_record(directory / name)["sha256"] == runtime[key] for key, name in files.items()),
            "preserved v1 runtime has changed; restore all pinned files before recovering this task")
    return path


def legacy_command(path, ledger, args):
    return [sys.executable, "-E", "-B", "-s", str(path), "--store", str(ledger.store),
            "--project-root", str(ledger.project_root), *args]


def serialized(method):
    """Keep read/modify/write under one store lock across separate CLI processes."""
    @wraps(method)
    def run(self, *args, **kwargs):
        self.store.mkdir(parents=True, exist_ok=True)
        with (self.store / ".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            return method(self, *args, **kwargs)
    return run


class Ledger:
    def __init__(self, store, project_root=None):
        self.store = Path(store)
        self.project_root = Path(project_root or Path(__file__).resolve().parents[2]).resolve()

    def _path(self, task_id):
        require(bool(TASK_ID.fullmatch(task_id)), "invalid task ID")
        return self.store / f"{task_id}.json"

    def _load(self, task_id):
        path = self._path(task_id)
        require(path.is_file(), f"task not found: {task_id}")
        task = json.loads(path.read_text(encoding="utf-8"))
        contract = task["contract"]
        require(task.get("version") == 2 and task.get("id") == task_id, "invalid ledger record")
        require(digest(contract) == task["contract_sha256"], "contract changed outside ledger")
        expected = {k: v for k, v in contract.items() if k != "work_packages"}
        require(all(task.get(k) == v for k, v in expected.items()), "contract fields changed outside ledger")
        require(("trust" in contract) == ("trust" in task) == ("trust_runtime" in task),
                "trust profile changed outside ledger")
        require(task["approval_gates"] == contract.get("approval_gates", []),
                "approval gates changed outside ledger")
        require(task["scope_id"] == digest(contract["scope_lock"])[:16], "scope_lock changed outside ledger")
        states = ACTIVE | TERMINAL | {"CREATED", "BLOCKED", "VERIFIED"}
        require(task["state"] in states and (task["state"] not in {"VERIFIED", "DELIVERED"} or "trust" in task)
                and (task["state"] != "COMPLETED" or "trust" not in task), "invalid stored state")
        require(len(contract["work_packages"]) == len(task["work_packages"]), "package count changed outside ledger")
        for plan, package in zip(contract["work_packages"], task["work_packages"]):
            require(all(package.get(k) == v for k, v in plan.items())
                    and package["required_level"] == plan.get("required_level", LEVELS[0]),
                    "work package contract changed outside ledger")
        return task

    def _save(self, task, action, *, require_chat=False, **details):
        task["events"].append({"at": timestamp(), "action": action, "state": task["state"], "details": details})
        return self._write(task, require_chat=require_chat)

    def _write(self, task, *, require_chat=False):
        path = self._path(task["id"])
        atomic_write(path, json.dumps(task, indent=2, ensure_ascii=False) + "\n")
        self._refresh_team_chat(task, required=require_chat)
        return task

    def _chat_path(self, task_id):
        return self.store.absolute() / task_id / "TEAM_CHAT.md"

    def _refresh_team_chat(self, task, *, required=False):
        """Project the authoritative snapshot while the caller holds the store lock."""
        if "room" not in task and task.get("team_protocol") != 2:
            return None
        path = self._chat_path(task["id"])
        readbacks = []
        for package in task["work_packages"]:
            if not self._revisions(package):
                continue
            brief_id = self._brief_id(task, package)
            ack = package["dialogue"].get("acknowledgement")
            if not ack or not self._ack_matches(package, ack, brief_id):
                readbacks.append((package["id"], brief_id, package["worker"]))
        contents = render_team_chat(task, readbacks, terminal=task["state"] in TERMINAL)
        try:
            if path.parent.is_symlink():
                raise OSError(f"symlink in task chat directory: {path.parent}")
            path.parent.mkdir(mode=0o700, exist_ok=True)
            if path.is_symlink() or not path.is_file() or path.read_bytes() != contents.encode("utf-8"):
                atomic_write(path, contents)
        except OSError as error:
            # JSON is already authoritative. A subsequent room read or write can repair the projection.
            message = f"TEAM_CHAT update failed for {path}: {error}"
            if required:
                raise OSError(message) from error
            print(message, file=sys.stderr)
        return str(path)

    @serialized
    def create(self, spec):
        validate_contract(spec, project_root=self.project_root)
        if "scope_change" in spec:
            parent = self._load(spec["scope_change"]["parent_task_id"])
            require(parent["scope_lock"] != spec["scope_lock"], "linked scope change requires a different Scope Lock")
        # Preserve every source field in the contract digest. Keep only existing
        # public fields at the top level so input cannot replace runtime metadata.
        fields = ("objective", "original_request", "orchestrator", "scope_lock", "context", "tools", "risks",
                  "acceptance_criteria", "approval_gates", "team_protocol", "scope_change", "trust")
        contract = {key: spec[key] for key in (*fields, "work_packages") if key in spec}
        require(contract.keys() == spec.keys(), "unknown contract fields")
        package_fields = {"id", "goal", "acceptance", "required_level", "ownership", "deliverables",
                          "role", "model", "brief_plan"}
        require(all(p.keys() <= package_fields for p in contract["work_packages"]), "unknown package fields")
        packages = [
            {**package, "required_level": package.get("required_level", LEVELS[0]),
             "worker": None, "handoff_ref": None, "artifact": None, "artifacts": [],
             "review": None, "attempt": 0}
            for package in contract["work_packages"]
        ]
        task = {
            **{k: contract[k] for k in fields if k in contract},
            "version": 2, "id": f"TASK-{uuid4().hex[:10].upper()}", "contract": contract,
            "contract_sha256": digest(contract), "scope_id": digest(spec["scope_lock"])[:16],
            "approval_gates": spec.get("approval_gates", []), "approvals": {},
            "state": "CREATED", "work_packages": packages, "events": [], "block": None,
        }
        if task.get("team_protocol") == 2:
            selection = catalog_models("astra", "sol")
            require(all(p.get("model", selection["sol"]) == selection["sol"] for p in packages),
                    f"new team packages use the latest visible Sol model {selection['sol']}")
            task["model_selection"] = selection
        if "trust" in task:
            if task["trust"]["version"] == 2:
                source = self._trust_file(task["trust"]["input"])
                require(source["sha256"] == trust_source_fact(task)["sha256"],
                        "current source differs from the frozen source FACT")
            task["trust_runtime"] = self._trust_runtime(task["trust"])
            return self._save(task, "CREATED", trust_runtime=task["trust_runtime"])
        return self._save(task, "CREATED")

    @staticmethod
    def _package(task, wp):
        for package in task["work_packages"]:
            if package["id"] == wp:
                return package
        raise GateError(f"unknown work package: {wp}")

    @staticmethod
    def _revisions(package):
        return package.get("dialogue", {}).get("revisions", [])

    @classmethod
    def _brief_id(cls, task, package):
        revisions = cls._revisions(package)
        if revisions:
            return revisions[-1]["brief_id"]
        return "BRIEF-" + digest([task["id"], task["contract_sha256"], package["id"]])[:20]

    def _render_brief(self, task, work, worker_model=None):
        """Render the frozen handoff and any operative clarification deltas from one snapshot."""
        contract = task["contract"]
        wp = work["id"]
        package = self._package(contract, wp)
        revisions = self._revisions(work)
        if worker_model is None:
            worker_model = package.get("model")
        if worker_model is None and (task.get("model_selection") or task.get("routing")):
            worker_model = self._routing_models(task)["sol"]
        sections = [
            f"Work package {wp} for task {task['id']}",
            f"Scope ID {task['scope_id']}",
            f"Contract SHA-256 {task['contract_sha256']}",
            f"Orchestrator {contract.get('orchestrator', '(unspecified)')}",
            f"Requested role {package.get('role', DEFAULT_WORKER_ROLE)}",
            f"Requested model {worker_model or 'latest visible Sol'}",
            f"Required evidence level {package.get('required_level', LEVELS[0])}",
            f"Original request\n{contract.get('original_request', '(unrecorded)')}",
            f"Task objective\n{contract['objective']}",
            f"Scope Lock\n{contract['scope_lock']}",
            f"Work package goal\n{package['goal']}",
        ]
        for heading, values in (
            ("Ownership", package.get("ownership", [])),
            ("Deliverables", package.get("deliverables", [])),
            ("Package acceptance", package.get("acceptance", [])),
            ("Task acceptance criteria", contract["acceptance_criteria"]),
            ("Tools", contract.get("tools", [])),
            ("Context", contract.get("context", [])),
            ("Risks", contract.get("risks", [])),
            ("Approval gates", contract.get("approval_gates", [])),
        ):
            entries = [value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, sort_keys=True)
                       for value in values]
            sections.append(f"{heading}\n" + ("\n".join(f"- {entry}" for entry in entries) or "(none recorded)"))
        if "brief_plan" in package:
            sections.extend(brief_sections(package["brief_plan"]))
        if contract.get("team_protocol") == 2:
            sections.insert(1, f"Brief ID {self._brief_id(task, work)}\nBrief revision {len(revisions)}")
            if revisions:
                sections.append(
                    "Apply the operative instructions in revision order within the original Scope Lock, "
                    "ownership, deliverables, and acceptance criteria. Flag any conflict to COS before proceeding."
                )
                for revision in revisions:
                    heading = f"Revision {revision['revision']} · {revision['brief_id']}"
                    if "dependency" in revision:
                        dependency = revision["dependency"]
                        text = (
                            f"{dependency['package']} has a revised brief {dependency['brief_id']}. "
                            "Use its refreshed collected output and recheck work that depends on it."
                        )
                    else:
                        answer = revision["payload"]
                        instructions = "\n".join(f"- {row['kind']} · {row['text']}" for row in answer["instructions"])
                        text = (f"Question {revision['question_id']} · {answer['answer']}\n"
                                f"Rationale · {answer['rationale']}\n{instructions}")
                    sections.append(f"{heading}\n{text}")
            sections.append(
                "On native kickoff, acknowledge readiness and wait for the COS to confirm verified routing, "
                "recorded ownership, and room registration before starting substantive work. "
                "For a revised brief, the current worker records a readback with ack-brief before collection."
            )
        sections.append(
            "Carry out this work package within the Scope Lock and your ownership. "
            "Preserve work outside your ownership. Obtain required approvals before acting. "
            "Return the actual deliverables, observed checks, and any blockers to the orchestrator. "
            "The named orchestrator owns decisions, dispatch, and acceptance. "
            "Share material observations, blockers, or questions in the team room when available. "
            "Use event IDs and short source references for native notifications. Read room deltas from the last cursor."
        )
        return "\n\n".join(sections)

    def brief(self, task_id, wp):
        task = self._load(task_id)
        return self._render_brief(task, self._package(task, wp))

    @staticmethod
    def _orchestrator(task, actor):
        expected = task["contract"].get("orchestrator")
        require(nonblank(actor) and nonblank(expected) and actor.strip() == expected.strip(),
                "operation requires the recorded orchestrator")
        return expected.strip()

    @staticmethod
    def _routing_models(task):
        if "model_selection" in task:
            selection = task["model_selection"]
        else:
            # Existing receipts preserve their concrete pair and plan IDs even after a catalog update.
            recorded = {(r["plan"]["orchestrator_model"], r["plan"]["invocation"]["model"])
                        for r in task.get("routing", {}).values()}
            require(len(recorded) <= 1, "historical routing contains inconsistent model selections")
            if recorded:
                astra, sol = next(iter(recorded))
                selection = {"astra": astra, "sol": sol}
            else:
                explicit = {p["model"] for p in task["work_packages"] if model_family(p.get("model")) == "sol"}
                require(len(explicit) <= 1, "historical contract contains inconsistent Sol models")
                selection = ({**catalog_models("astra"), "sol": next(iter(explicit))} if explicit
                             else catalog_models("astra", "sol"))
        require(fields_match(selection, {"astra", "sol"})
                and all(model_family(slug) == family for family, slug in selection.items()),
                "task model selection must identify concrete Astra and Sol models")
        return selection

    def _dispatch_plan(self, task, package, actor, kind, native_role="worker"):
        actor = self._orchestrator(task, actor)
        require(task["state"] in ACTIVE, "dispatch planning requires an active task")
        require(kind in {"worker", "verifier"}, "invalid dispatch kind")
        role = package.get("role", DEFAULT_WORKER_ROLE) if kind == "worker" else "independent_verifier"
        require(role in FEI_ROLES, "native dispatch plan requires a recognized Fei role")
        require(native_role in ("worker", role), "native role must be worker or the designated Fei role")
        selection = self._routing_models(task)
        if kind == "worker":
            require(package.get("model", selection["sol"]) == selection["sol"],
                    "native dispatch requires the task's Sol model")
            self._require_dependencies(task, package)
        plan = {
            "task_id": task["id"], "wp": package["id"], "actor": actor, "kind": kind, "role": role,
            "scope_id": task["scope_id"], "contract_sha256": task["contract_sha256"],
            "attempt": package["attempt"] + (not package["worker"]),
            "orchestrator_model": selection["astra"],
            "invocation": {"agent_type": native_role, "model": selection["sol"],
                           "fork_turns": "none", "reasoning_effort": "high"},
        }
        if kind == "verifier" and self._revisions(package):
            require(package["artifacts"], "verifier routing for a revised brief requires collected artifacts")
            self._require_collected_brief(task, package)
            plan.update(brief_id=self._brief_id(task, package), collection_sha256=digest(package["artifacts"]))
        return {**plan, "plan_id": digest(plan)}

    def dispatch_plan(self, task_id, wp, actor, kind="worker", native_role="worker"):
        task = self._load(task_id)
        package = self._package(task, wp)
        plan = self._dispatch_plan(task, package, actor, kind, native_role)
        if kind == "worker":
            plan["brief"] = self._render_brief(task, package, plan["invocation"]["model"])
        return plan

    @serialized
    def routing_receipt(self, task_id, wp, actor, receipt, kind="worker", native_role="worker"):
        task = self._load(task_id)
        plan = self._dispatch_plan(task, self._package(task, wp), actor, kind, native_role)
        status, reasons = validate_route_evidence(receipt, plan)
        routing_id = "ROUTE-" + digest([plan["plan_id"], receipt["native_id"]])[:20]
        routes = task.setdefault("routing", {})
        record = {"routing_id": routing_id, "plan": plan, "receipt": receipt, "status": status, "reasons": reasons}
        previous = routes.get(routing_id)
        if previous:
            original = previous["receipt"]
            require(all(receipt.get(key) == value for key, value in original.items()),
                    "routing receipt can only add evidence to the same native invocation")
            if record == previous:
                return record
        require(not any(r["receipt"]["native_id"] == receipt["native_id"]
                        and r["receipt"]["actor"] != receipt["actor"] for r in routes.values()),
                "native ID is already bound to another actor")
        routes[routing_id] = record
        self._save(task, "ROUTING_RECORDED", wp=wp, routing_id=routing_id, status=status)
        return record

    def _routing_gate(self, task, package, actor, routing_id, member, kind, ref=None):
        if task.get("team_protocol") != 2 and actor is None and routing_id is None:
            return
        record = task.get("routing", {}).get(routing_id, {})
        require(record.get("status") == "VERIFIED",
                "operation requires verified routing for this package attempt")
        plan = self._dispatch_plan(task, package, actor, kind, record["plan"]["invocation"]["agent_type"])
        require(record["plan"] == plan,
                "operation requires verified routing for this package attempt")
        receipt = record["receipt"]
        require(receipt["actor"] == member and (ref is None or receipt["native_id"] == ref),
                "routing receipt must match the native actor and handoff reference")
        require(validate_route_evidence(receipt, plan)[0] == "VERIFIED",
                "routing evidence no longer matches this dispatch")
        if kind == "verifier" and task.get("team_protocol") == 2:
            primary = [e["details"].get("routing_id") for e in task["events"]
                       if e["action"] in {"DELEGATED", "HANDOFF_RECORDED"} and e["details"].get("wp") == package["id"]]
            require(primary and task["routing"][primary[-1]]["receipt"]["native_id"] != receipt["native_id"],
                    "independent reviewer must have a distinct native ID")

    @serialized
    def room_create(self, task_id, actor):
        task = self._load(task_id)
        cos = self._orchestrator(task, actor)
        if "room" not in task:
            require(task["state"] in ACTIVE, "room creation requires an active task")
            task["room"] = {"id": f"ROOM-{task_id}", "members": {cos: {"role": "orchestrator"}}, "events": []}
            self._save(task, "ROOM_CREATED", require_chat=True, actor=cos)
        else:
            self._refresh_team_chat(task, required=True)
        return {"room_id": task["room"]["id"], "orchestrator": cos, "chat_path": str(self._chat_path(task_id))}

    @staticmethod
    def _room(task):
        require("room" in task, "team room has not been created")
        return task["room"]

    @serialized
    def room_register(self, task_id, actor, routing_id):
        task = self._load(task_id)
        self._orchestrator(task, actor)
        require(task["state"] in ACTIVE, "room registration requires an active task")
        room = self._room(task)
        record = task.get("routing", {}).get(routing_id, {})
        require(record.get("status") == "VERIFIED", "room registration requires verified native routing")
        receipt = record["receipt"]
        require(validate_route_evidence(receipt, record["plan"])[0] == "VERIFIED",
                "room membership requires current native routing evidence")
        member = receipt["actor"]
        info = {"native_id": receipt["native_id"], "role": record["plan"]["role"], "routing_id": routing_id}
        previous = room["members"].get(member)
        if previous:
            require(previous.get("native_id") == info["native_id"],
                    "room actor is already bound to a different identity")
            return {"room_id": room["id"], "actor": member, **previous}
        room["members"][member] = info
        self._save(task, "ROOM_MEMBER_REGISTERED", actor=member, routing_id=routing_id)
        return {"room_id": room["id"], "actor": member, **info}

    @serialized
    def room_post(self, task_id, actor, kind, topic, text, key, recipient=None, refs=(), reply_to=None):
        task = self._load(task_id)
        room = self._room(task)
        actor = registered_actor(room, actor)
        if recipient is not None:
            recipient = registered_actor(room, recipient)
        require(kind in ROOM_KINDS, "invalid room event kind")
        if kind in {"decision", "dispatch"}:
            self._orchestrator(task, actor)
        require(all(map(nonblank, (topic, text, key))) and all(map(nonblank, refs)),
                "room event requires a topic, message, idempotency key, and nonempty references")
        if reply_to is not None:
            require(kind == "answer", "reply-to requires an answer event")
            question = next((event for event in room["events"] if event["event_id"] == reply_to), None)
            require(question and question["kind"] == "question", "reply-to must identify a room question")
            require(question["recipient"] == actor and question["actor"] != actor,
                    "only the question's recipient may record a linked answer")
            require(recipient is None or recipient == question["actor"],
                    "a linked answer must be addressed to the question's author")
            recipient = question["actor"]
        cursor = len(room["events"])
        event = self._room_event(task, actor, kind, topic, text, key, recipient, refs, reply_to=reply_to)
        if event["seq"] > cursor:
            self._write(task)
        else:
            self._refresh_team_chat(task)
        return event

    def _room_event(self, task, actor, kind, topic, text, key, recipient, refs, dialogue=None, *, reply_to=None):
        room = self._room(task)
        data = {"actor": actor, "recipient": recipient, "topic": topic, "text": text,
                "kind": kind, "refs": list(refs), "key": key}
        identity = [room["id"], actor, key]
        if dialogue is not None:
            data["dialogue"] = dialogue
            identity.append("dialogue")
        if reply_to is not None:
            data["reply_to"] = reply_to
        event_id = "EVT-" + digest(identity)[:20]
        for event in room["events"]:
            if event["event_id"] == event_id:
                prior = {field: value for field, value in event.items() if field not in {"event_id", "seq", "at"}}
                require(prior == data,
                        "room idempotency key is already used for a different event")
                return event
        require(task["state"] not in TERMINAL, "terminal task room is read-only")
        event = {**data, "event_id": event_id, "seq": len(room["events"]) + 1, "at": timestamp()}
        room["events"].append(event)
        return event

    @serialized
    def room_read(self, task_id, actor, after=0):
        task = self._load(task_id)
        room = self._room(task)
        actor = registered_actor(room, actor)
        cursor = len(room["events"])
        require(isinstance(after, int) and 0 <= after <= cursor, "room cursor is out of range")
        return {"room_id": room["id"], "cursor": cursor, "members": room["members"],
                "events": room["events"][after:], "chat_path": self._refresh_team_chat(task, required=True)}

    def _dialogue_package(self, task, wp):
        require(task.get("team_protocol") == 2 and task["state"] in ACTIVE | {"BLOCKED"},
                "dialogue requires a nonterminal protocol-2 task with active or blocked work")
        self._room(task)
        return self._package(task, wp)

    @staticmethod
    def _dialogue_state(package):
        return package.setdefault("dialogue", {"questions": {}, "revisions": [], "acknowledgement": None})

    def _current_worker(self, task, package):
        worker = package["worker"]
        member = self._room(task)["members"].get(worker, {})
        require(worker and package["handoff_ref"] and member.get("native_id") == package["handoff_ref"],
                "dialogue requires a registered current worker")
        return worker

    @serialized
    def question(self, task_id, wp, actor, key, payload):
        task = self._load(task_id)
        package = self._dialogue_package(task, wp)
        current_worker = self._current_worker(task, package)
        actor = registered_actor(self._room(task), actor)
        cos = task["contract"]["orchestrator"].strip()
        require(actor in {current_worker, cos}, "question requires the current worker or recorded orchestrator")
        require(nonblank(key), "question requires an idempotency key")
        validate_question(payload)
        questions = self._dialogue_state(package)["questions"]
        question_id = "Q-" + digest([task_id, wp, actor, key])[:20]
        if question_id in questions:
            existing = questions[question_id]
            require(existing["payload"] == payload, "question key is already used for a different question")
            self._refresh_team_chat(task)
            return existing
        question = {
            "question_id": question_id, "actor": actor, "key": key, "status": "OPEN",
            "brief_id": self._brief_id(task, package), "payload": payload,
        }
        target = current_worker if actor == cos else cos
        event = self._room_event(
            task, actor, "question", wp, payload["question"], question_id, target,
            [item["source"] for item in payload["evidence"]], {"wp": wp, **question},
        )
        question["room_event_id"] = event["event_id"]
        questions[question_id] = question
        self._save(task, "QUESTION_OPENED", wp=wp, question_id=question_id, room_event_id=event["event_id"])
        return question

    def _append_revision(self, task, package, **delta):
        revisions = self._dialogue_state(package)["revisions"]
        revision = {"wp": package["id"], "revision": len(revisions) + 1,
                    "base_brief_id": self._brief_id(task, package), **delta}
        revision["brief_id"] = "BRIEF-" + digest(revision)[:20]
        revisions.append(revision)
        return revision

    @serialized
    def resolve_question(self, task_id, wp, actor, question_id, brief_id, payload):
        task = self._load(task_id)
        actor = self._orchestrator(task, actor)
        package = self._dialogue_package(task, wp)
        dialogue = self._dialogue_state(package)
        question = dialogue["questions"].get(question_id)
        require(question is not None, "unknown question for this package")
        validate_resolution(payload, question)
        if question["status"] == "ANSWERED":
            prior = question["resolution"]
            require(prior["payload"] == payload and prior["base_brief_id"] == brief_id,
                    "question already answered with a different resolution")
            self._refresh_team_chat(task)
            return prior
        self._require_current_brief(task, package, brief_id)
        revision = self._append_revision(task, package, question_id=question_id, payload=payload)
        affected = [wp]
        for dependent in task["work_packages"]:
            if wp in self._upstream(task, dependent):
                self._append_revision(task, dependent, dependency={"package": wp, "brief_id": revision["brief_id"]})
                affected.append(dependent["id"])
        event = self._room_event(
            task, actor, "decision", wp, payload["answer"], revision["brief_id"], package["worker"],
            [question["room_event_id"]], {**revision, "affected_packages": affected},
        )
        result = {**revision, "affected_packages": affected, "room_event_id": event["event_id"]}
        question.update(status="ANSWERED", resolution=result)
        self._save(task, "BRIEF_REVISED", wp=wp, question_id=question_id, brief_id=revision["brief_id"],
                   affected_packages=affected, room_event_id=event["event_id"])
        return result

    @serialized
    def ack_brief(self, task_id, wp, actor, brief_id, note):
        task = self._load(task_id)
        package = self._dialogue_package(task, wp)
        worker = self._current_worker(task, package)
        require(registered_actor(self._room(task), actor) == worker, "acknowledgement requires the current worker")
        require(self._revisions(package) and nonblank(note), "acknowledgement requires a revised brief and readback")
        self._require_current_brief(task, package, brief_id)
        dialogue = self._dialogue_state(package)
        record = {"actor": worker, "native_id": package["handoff_ref"], "attempt": package["attempt"],
                  "brief_id": brief_id, "note": note}
        existing = dialogue["acknowledgement"]
        if existing and self._ack_matches(package, existing, brief_id):
            require(existing["note"] == note, "brief already acknowledged with a different readback")
            self._refresh_team_chat(task)
            return existing
        key = f"{brief_id}:{package['attempt']}:{package['handoff_ref']}"
        event = self._room_event(
            task, worker, "status", wp, note, key, task["contract"]["orchestrator"].strip(),
            [brief_id], {"wp": wp, **record},
        )
        record["room_event_id"] = event["event_id"]
        dialogue["acknowledgement"] = record
        self._save(task, "BRIEF_ACKNOWLEDGED", wp=wp, **record)
        return record

    @staticmethod
    def _ack_matches(package, record, brief_id):
        return (record["actor"] == package["worker"] and record["native_id"] == package["handoff_ref"]
                and record["attempt"] == package["attempt"] and record["brief_id"] == brief_id)

    def _require_current_brief(self, task, package, brief_id):
        require(brief_id == self._brief_id(task, package),
                f"{package['id']} requires the current brief ID; missing or obsolete brief")

    @staticmethod
    def _require_no_blocking_questions(package):
        pending = [q["question_id"] for q in package.get("dialogue", {}).get("questions", {}).values()
                   if q["status"] == "OPEN" and q["payload"]["blocking"]]
        require(not pending, f"{package['id']} has a blocking question awaiting COS: {', '.join(pending)}")

    def _require_ack(self, task, package):
        if self._revisions(package):
            ack = package["dialogue"]["acknowledgement"]
            require(ack and self._ack_matches(package, ack, self._brief_id(task, package)),
                    f"{package['id']} requires current worker acknowledgement of the revised brief")

    def _require_collected_brief(self, task, package):
        self._require_no_blocking_questions(package)
        if self._revisions(package):
            self._require_current_brief(task, package, package.get("collected_brief_id"))
            self._require_ack(task, package)

    def _upstream(self, task, package):
        def refs(work):
            return [item["package"] for item in work.get("brief_plan", {}).get("dependencies", [])]

        pending = refs(package)
        seen = set()
        while pending:
            wp = pending.pop()
            if wp not in seen:
                seen.add(wp)
                pending.extend(refs(self._package(task, wp)))
        return seen

    def _require_dependencies(self, task, package):
        for wp in sorted(self._upstream(task, package)):
            prior = self._package(task, wp)
            self._require_collected_brief(task, prior)
            require(prior["artifacts"] and all(self._current_task_file(task, record)
                                               for record in prior["artifacts"]),
                    f"dependency {wp} requires current collected artifacts")

    @staticmethod
    def _derived(task):
        packages = task["work_packages"]
        if all(p["artifacts"] for p in packages):
            return "VERIFYING" if any(p["review"] for p in packages) else "COLLECTED"
        if any(p["handoff_ref"] and not p["artifacts"] for p in packages):
            return "DELEGATED"
        return "RUNNING"

    def _stale(self, task):
        stale = {}
        for package in task["work_packages"]:
            if package["artifacts"] and self._revisions(package) and (
                package.get("collected_brief_id") != self._brief_id(task, package)
                or (package["review"] and package["review"].get("brief_id") != self._brief_id(task, package))
            ):
                stale[package["id"]] = "brief"
            elif any(not self._current_task_file(task, record) for record in package["artifacts"]):
                stale[package["id"]] = "artifact"
            elif package["review"] and not self._current_task_file(task, package["review"]["proof"]):
                stale[package["id"]] = "evidence"
        if "trust" in task:
            reviews = [package for package in task["work_packages"]
                       if package["review"] and package["review"]["verdict"] == "PASS"]
            if reviews:
                try:
                    source = self._trust_file(task["trust"]["input"])
                except (GateError, OSError):
                    source = None
                for package in reviews:
                    if not source or package["review"].get("trust_input") != source:
                        stale.setdefault(package["id"], "input")
        return stale

    @serialized
    def start(self, task_id):
        task = self._load(task_id)
        require(task["state"] == "CREATED", "start requires CREATED")
        if "trust" in task:
            self._require_trust_runtime(task)
        task["state"] = "RUNNING"
        return self._save(task, "STARTED")

    def _assign(self, task_id, wp, worker, ref, *, replacement=False, reason=None, actor=None, routing_id=None):
        task = self._load(task_id)
        require(task["state"] in ACTIVE, "assignment requires an active task")
        package = self._package(task, wp)
        previous = package["worker"]
        if replacement:
            require(previous and not package["artifacts"], "handoff requires assigned and uncollected work")
        require((replacement or previous is None) and nonblank(worker), "assignment requires a new worker")
        worker = worker.strip()
        require(not previous or worker.casefold() != previous.casefold(), "handoff requires a different worker")
        orchestrator = task["contract"].get("orchestrator")
        if orchestrator:
            require(worker.casefold() != orchestrator.strip().casefold(),
                    "orchestrator cannot be a contributing worker")
            require(ref is not None, "COS package requires delegation with a native handoff reference")
        if task.get("team_protocol") == 2 or routing_id is not None:
            self._routing_gate(task, package, actor, routing_id, worker, "worker", ref)
        # Existing PASS reviews cannot remain independent if their reviewer
        # joins the contributing team before completion.
        require(not any(p["review"] and p["review"]["verdict"] == "PASS"
                        and p["review"]["reviewer"].casefold() == worker.casefold()
                        for p in task["work_packages"]),
                "an existing verifier cannot join the contributing team")
        previous_ref = package["handoff_ref"]
        package.update(worker=worker, handoff_ref=ref, attempt=package["attempt"] + (not replacement))
        task["state"] = self._derived(task)
        if replacement:
            return self._save(task, "HANDOFF_RECORDED", wp=wp, worker=worker, ref=ref,
                              previous_worker=previous, previous_ref=previous_ref, reason=reason,
                              routing_id=routing_id)
        return self._save(task, "DELEGATED" if ref else "ASSIGNED", wp=wp, worker=worker, ref=ref,
                          routing_id=routing_id)

    @serialized
    def delegate(self, task_id, wp, worker, ref, actor=None, routing_id=None):
        require(nonblank(ref), "delegate requires a native handoff reference")
        return self._assign(task_id, wp, worker, ref.strip(), actor=actor, routing_id=routing_id)

    @serialized
    def handoff(self, task_id, wp, worker, ref, actor, reason, routing_id=None):
        task = self._load(task_id)
        self._orchestrator(task, actor)
        require(nonblank(ref) and nonblank(reason), "handoff requires a native reference and reason")
        return self._assign(task_id, wp, worker, ref.strip(), replacement=True, reason=reason.strip(),
                            actor=actor, routing_id=routing_id)

    @serialized
    def assign(self, task_id, wp, worker):
        return self._assign(task_id, wp, worker, None)

    @serialized
    def collect(self, task_id, wp, filepath, brief_id=None):
        task = self._load(task_id)
        require(task["state"] in ACTIVE, "collection requires an active task")
        package = self._package(task, wp)
        require(package["worker"] and not package["artifacts"], "collect requires assigned and uncollected work")
        self._require_no_blocking_questions(package)
        if self._revisions(package) or brief_id is not None:
            self._require_current_brief(task, package, brief_id)
            self._require_ack(task, package)
        if task.get("team_protocol") == 2:
            self._require_dependencies(task, package)
        paths = [filepath] if isinstance(filepath, (str, Path)) else filepath
        if "trust" in task:
            self._require_trust_runtime(task)
        artifacts = [self._task_file_record(task, path) for path in paths]
        require(artifacts and len({a["path"] for a in artifacts}) == len(artifacts),
                "collect requires distinct artifact files")
        if "trust" in task:
            self._require_trust_manifest(package, artifacts)
        for work in task["work_packages"]:
            if work["review"]:
                require_separate(work["review"]["proof"], artifacts)
        package.update(artifact=artifacts[0], artifacts=artifacts)
        details = {"artifacts": artifacts}
        if brief_id is not None:
            package["collected_brief_id"] = brief_id
            details["brief_id"] = brief_id
        task["state"] = self._derived(task)
        return self._save(task, "COLLECTED", wp=wp, **details)

    def _ready_for_review(self, task, package):
        require(task["state"] in {"COLLECTED", "VERIFYING"} and package["artifacts"],
                "review requires all actual work packages collected")
        self._require_collected_brief(task, package)
        if task.get("team_protocol") == 2:
            self._require_dependencies(task, package)

    @serialized
    def begin_review(self, task_id, wp):
        task = self._load(task_id)
        self._ready_for_review(task, self._package(task, wp))
        task["state"] = "VERIFYING"
        return self._save(task, "VERIFICATION_STARTED", wp=wp)

    @serialized
    def review(self, task_id, wp, reviewer, verdict, evidence, level, actor=None, routing_id=None, brief_id=None):
        task = self._load(task_id)
        package = self._package(task, wp)
        self._ready_for_review(task, package)
        if self._revisions(package) or brief_id is not None:
            self._require_current_brief(task, package, brief_id)
        require(not package["review"], "review already recorded; invalidate or retry first")
        require(nonblank(reviewer), "reviewer must be nonempty text")
        reviewer = reviewer.strip()
        orchestrator = task["contract"].get("orchestrator")
        if orchestrator:
            require(reviewer.casefold() != orchestrator.strip().casefold(), "orchestrator cannot be a reviewer")
        contributor_ids = {p["worker"].casefold() for p in task["work_packages"] if p["worker"]}
        contributor_ids |= {e["details"]["worker"].casefold() for e in task["events"]
                            if e["action"] in {"ASSIGNED", "DELEGATED", "HANDOFF_RECORDED"}}
        require(reviewer.casefold() not in contributor_ids,
                "reviewer must be distinct from contributing workers")
        self._routing_gate(task, package, actor, routing_id, reviewer, "verifier")
        require(verdict in VERDICTS and level in LEVELS, "invalid verdict or level")
        require(verdict != "PASS" or satisfies(level, package["required_level"]),
                "verification level does not satisfy the package contract")
        require(all(self._current_task_file(task, artifact) for artifact in package["artifacts"]),
                "worker artifact absent or modified")
        if "trust" in task:
            self._require_trust_runtime(task)
        proof = self._task_file_record(task, evidence)
        for work in task["work_packages"]:
            require_separate(proof, work["artifacts"])
        trust_input = None
        if "trust" in task and verdict == "PASS":
            trust_input = self._trust_file(task["trust"]["input"])
            if task["trust"]["version"] == 2:
                require(trust_input["sha256"] == trust_source_fact(task)["sha256"],
                        "current source differs from the frozen source FACT")
                require(proof["sha256"] != trust_input["sha256"]
                        and proof["resolved_path"] != str(self.project_root / trust_input["path"]),
                        "independent proof must differ from the frozen source")
                for event in task["events"]:
                    old = event["details"]
                    if (event["action"] == "REVIEWED" and old["wp"] == wp
                            and (old["artifacts"] != package["artifacts"] or old["verdict"] != "PASS")):
                        require(proof["sha256"] != old["proof"]["sha256"],
                                "independent proof must be refreshed after a failed or changed contribution")
        if self._revisions(package):
            previous_proofs = [e["details"]["proof"] for e in task["events"] if e["action"] == "REVIEWED"
                               and e["details"]["wp"] == wp and e["details"].get("brief_id") != brief_id]
            require(all(proof["resolved_path"] != old["resolved_path"] and proof["sha256"] != old["sha256"]
                        for old in previous_proofs), "independent evidence belongs to an obsolete brief")
        package["review"] = {
            "reviewer": reviewer, "verdict": verdict, "level": level,
            "evidence": proof["path"], "evidence_sha256": proof["sha256"], "proof": proof,
            "artifacts": package["artifacts"], "routing_id": routing_id,
        }
        if brief_id is not None:
            package["review"]["brief_id"] = brief_id
        if trust_input:
            package["review"]["trust_input"] = trust_input
        task["state"] = {"PASS": "VERIFYING", "FAIL": "BLOCKED", "INCONCLUSIVE": "INCONCLUSIVE"}[verdict]
        if verdict != "PASS":
            task["block"] = {"kind": "review", "wp": wp}
        return self._save(task, "REVIEWED", wp=wp, **package["review"])

    @serialized
    def approve(self, task_id, gate, by):
        task = self._load(task_id)
        require(task["state"] not in TERMINAL, "terminal task cannot receive approval")
        require(gate in task["approval_gates"] and nonblank(by), "approval requires a defined gate and attribution")
        task["approvals"][gate] = {"by": by.strip(), "at": timestamp()}
        return self._save(task, "APPROVAL_RECORDED", gate=gate, by=by.strip())

    def _require_independent_acceptance(self, task):
        artifacts = [artifact for package in task["work_packages"] for artifact in package["artifacts"]]
        for package in task["work_packages"]:
            self._require_collected_brief(task, package)
            review = package["review"]
            require(package["worker"] and package["artifacts"] and review
                    and review["verdict"] == "PASS" and review["artifacts"] == package["artifacts"]
                    and satisfies(review["level"], package["required_level"]),
                    f'{package["id"]} lacks a qualifying review of its artifacts')
            if self._revisions(package):
                self._require_current_brief(task, package, review.get("brief_id"))
            require_separate(review["proof"], artifacts)
        stale = self._stale(task)
        require(not stale, f"files have changed or disappeared: {stale}")
        missing = sorted(set(task["approval_gates"]) - task["approvals"].keys())
        require(not missing, f"required approvals not recorded: {missing}")
        return artifacts

    def _trust_runtime(self, profile):
        driver = trust_driver(profile)
        store = self.store.resolve()
        require(self.project_root.is_dir() and store.is_relative_to(self.project_root)
                and store == self.store.absolute(),
                "trust requires a canonical ledger store inside the project root")
        runtime = {
            "project_root": str(self.project_root),
            "store": str(store),
            "ledger_sha256": file_record(__file__)["sha256"],
            "driver_sha256": file_record(driver.__file__)["sha256"],
            "team_runtime_sha256": file_record(team_runtime.__file__)["sha256"],
            "model_policy_sha256": file_record(model_policy.__file__)["sha256"],
            "check_version": driver.CHECK_VERSION,
        }
        if profile["version"] == 2:
            _, _, checksum = driver.implementation(profile["task_class"])
            runtime.update(implementation_sha256=checksum,
                           file_driver_sha256=file_record(trust_driver().__file__)["sha256"])
        return runtime

    def _require_trust_runtime(self, task):
        require("trust" in task, "operation requires a qualified trust task")
        require(task["events"][0]["details"].get("trust_runtime")
                == task["trust_runtime"] == self._trust_runtime(task["trust"]),
                "trust runtime, workspace or store changed; restore the frozen environment or use an approved new task")

    @staticmethod
    def _latest_event(task, *actions):
        return next((event for event in reversed(task["events"]) if event["action"] in actions), {})

    @staticmethod
    def _check_attempts(task):
        return sum(event["action"] == "TRUST_CHECK_STARTED" for event in task["events"])

    def _require_check_budget(self, task):
        require(self._check_attempts(task) < task["trust"]["budget"]["max_attempts"],
                f'{task["trust"]["task_class"]} check attempt budget exhausted')

    def _trust_file(self, relative, *, missing_ok=False):
        driver = trust_driver()
        try:
            return driver.file_record(self.project_root, relative, missing_ok=missing_ok)
        except driver.TrustError as error:
            raise GateError(str(error)) from error

    def _task_file_record(self, task, filepath):
        if "trust" not in task:
            return file_record(filepath)
        path = Path(os.path.abspath(filepath))
        require(path.is_relative_to(self.project_root), "trust artifacts and independent proof are project-local")
        snapshot = self._trust_file(path.relative_to(self.project_root).as_posix())
        return {**snapshot, "path": str(path), "resolved_path": str(path)}

    def _current_task_file(self, task, record):
        if "trust" not in task:
            return current(record)
        try:
            return self._task_file_record(task, record["path"]) == record
        except (GateError, OSError):
            return False

    def _require_trust_manifest(self, package, artifacts):
        paths = {item["path"] for item in artifacts}
        for relative in package["deliverables"]:
            path = str(self.project_root / relative)
            require(path in paths,
                    f'{package["id"]} collection is missing declared deliverable {relative}')

    def _require_trust_check(self, task):
        self._require_trust_runtime(task)
        profile = task["trust"]
        driver = trust_driver(profile)
        check_id = profile["task_class"]
        event = self._latest_event(task, "TRUST_CHECK_STARTED", "TRUST_CHECK_FINISHED")
        require(event.get("action") == "TRUST_CHECK_FINISHED",
                f"required check {check_id} has no completed run")
        result = event["details"]
        require(result["status"] == "PASS" and result["exit_code"] == 0,
                f"required check {check_id} did not pass: {result['status']}: {result['reason']}")
        require(result["task_id"] == task["id"] and result["contract_sha256"] == task["contract_sha256"]
                and result["check_id"] == check_id and result["check_version"] == driver.CHECK_VERSION,
                f"required check {check_id} belongs to a different contract or check version")
        if profile["version"] == 2:
            require(result.get("implementation_sha256") == task["trust_runtime"]["implementation_sha256"]
                    and isinstance(result.get("evidence"), dict) and result["evidence"],
                    f"required check {check_id} lacks current implementation or outcome evidence")
        require(result["input"]["sha256"] == trust_source_fact(task)["sha256"],
                "checked source does not match the frozen source FACT")
        for name, relative in (("input", task["trust"]["input"]), ("artifact", task["trust"]["artifact"]),
                               ("log", result["log"]["path"])):
            require(self._trust_file(relative) == result[name],
                    f"required check {check_id} {name} changed; rerun verification")
        return result

    @serialized
    def run_check(self, task_id, check_id, actor):
        task = self._load(task_id)
        self._orchestrator(task, actor)
        self._require_trust_runtime(task)
        require(check_id in task["trust"]["required_checks"], "check is not registered for this task")
        require(task["state"] in ACTIVE, "check requires an active task; resume or reopen before rerunning")
        try:
            self._require_trust_check(task)
        except (GateError, OSError):
            pass
        else:
            return task
        self._require_check_budget(task)
        profile = task["trust"]
        driver = trust_driver(profile)
        attempt = self._check_attempts(task) + 1
        context = {"task_id": task_id, "contract_sha256": task["contract_sha256"], "check_id": check_id,
                   "check_version": driver.CHECK_VERSION, "attempt": attempt}
        if profile["version"] == 2:
            context["implementation_sha256"] = task["trust_runtime"]["implementation_sha256"]
        previous_state = task["state"]
        task["state"] = "BLOCKED"
        task["block"] = {"kind": "trust_check", "from": previous_state,
                         "reason": f"check {check_id} attempt {attempt} started without a recorded outcome"}
        self._save(task, "TRUST_CHECK_STARTED", **context)
        try:
            source_sha256 = trust_source_fact(task)["sha256"]
            if profile["version"] == 1:
                result = driver.run_check(self.project_root, profile["input"], profile["artifact"],
                                          profile["budget"]["timeout_seconds"])
                if result["input"] and result["input"]["sha256"] != source_sha256:
                    result.update(status="BLOCKED", reason="checked source differs from the frozen release ZIP FACT")
            else:
                result = driver.run_check(
                    self.project_root, check_id, profile["input"], profile["artifact"], profile["delivery"],
                    profile["budget"]["timeout_seconds"], source_sha256,
                    task["trust_runtime"]["implementation_sha256"],
                )
        except KeyboardInterrupt:
            result = {"status": "CANCELLED", "exit_code": None, "reason": "check interrupted"}
        except (driver.TrustError, OSError) as error:
            result = {"status": "BLOCKED", "exit_code": None, "reason": str(error)}
        logfile = self.store.absolute() / task_id / f"trust-check-{attempt}-{check_id}.json"
        require(logfile.parent.resolve() == logfile.parent and not logfile.exists() and not logfile.is_symlink(),
                "check log path changed; inspect the task store before resuming")
        logfile.parent.mkdir(exist_ok=True, mode=0o700)
        envelope = {**result, **context}
        atomic_write(logfile, json.dumps(envelope, ensure_ascii=False, indent=2) + "\n")
        record = {k: v for k, v in envelope.items() if k not in {"stdout", "stderr"}}
        record["log"] = self._trust_file(logfile.relative_to(self.project_root).as_posix())
        if result["status"] == "PASS" and result["exit_code"] == 0:
            task["state"] = previous_state
            task["block"] = None
        else:
            task["block"]["reason"] = f"{check_id}: {result['status']}: {result['reason']}"
        return self._save(task, "TRUST_CHECK_FINISHED", **record)

    def _require_trust_acceptance(self, task):
        result = self._require_trust_check(task)
        artifacts = self._require_independent_acceptance(task)
        artifact = str(self.project_root / task["trust"]["artifact"])
        require(any(record["path"] == record["resolved_path"] == artifact
                    and record["sha256"] == result["artifact"]["sha256"]
                    and record["bytes"] == result["artifact"]["bytes"] for record in artifacts),
                "the checked artifact is absent from the independently reviewed contribution")
        members = self._room(task)["members"]
        routes = task["routing"]
        # Route validation also reopens the original cited client metadata after completion.
        review_task = {**task, "state": "VERIFYING"}
        actor = task["orchestrator"]
        for work in task["work_packages"]:
            self._require_trust_manifest(work, work["artifacts"])
            assignment = next((event["details"] for event in reversed(task["events"])
                               if event["action"] in {"DELEGATED", "HANDOFF_RECORDED"}
                               and event["details"]["wp"] == work["id"]), None)
            require(assignment, "trust acceptance requires a recorded native assignment")
            self._routing_gate(review_task, work, actor, assignment["routing_id"], work["worker"],
                               "worker", work["handoff_ref"])
            review = work["review"]
            self._routing_gate(review_task, work, actor, review["routing_id"], review["reviewer"], "verifier")
            for member, routing_id in ((work["worker"], assignment["routing_id"]),
                                       (review["reviewer"], review["routing_id"])):
                require(members.get(member, {}).get("native_id") == routes[routing_id]["receipt"]["native_id"],
                        "trust acceptance requires registered native room membership")
            require(review["trust_input"] == result["input"],
                    "independent review covers a different source version; retry the review")
            require(review["proof"]["sha256"] != result["log"]["sha256"]
                    and review["proof"]["resolved_path"] != str(self.project_root / result["log"]["path"]),
                    "independent evidence must differ from the machine check log")
        return result

    @serialized
    def complete(self, task_id, actor=None):
        task = self._load(task_id)
        if "trust" in task:
            self._orchestrator(task, actor)
            block = task["block"] or {}
            require(block.get("kind") != "trust_check", f"completion blocked: {block.get('reason')}")
        require(task["state"] == "VERIFYING", "completion requires independent verification of collected work")
        if "trust" in task:
            result = self._require_trust_acceptance(task)
            task["state"] = "VERIFIED"
            return self._save(task, "VERIFIED", check_attempt=result["attempt"])
        self._require_independent_acceptance(task)
        task["state"] = "COMPLETED"
        return self._save(task, "COMPLETED")

    def _require_delivery(self, task):
        event = self._latest_event(task, "DELIVERED")
        require(event, "no local delivery receipt recorded")
        destination = self._trust_file(task["trust"]["delivery"])
        label = "inventory" if task["trust"]["version"] == 1 else "artifact"
        require(event["details"]["file"] == destination,
                f"delivered {label} changed; restore the published file or reopen the task")
        return destination

    @serialized
    def deliver(self, task_id, actor):
        task = self._load(task_id)
        self._orchestrator(task, actor)
        require(task["state"] in {"VERIFIED", "DELIVERED"}, "delivery requires a verified trust task")
        result = self._require_trust_acceptance(task)
        if task["state"] == "DELIVERED":
            self._require_delivery(task)
            return task
        profile = task["trust"]
        driver = trust_driver(profile)
        intent = {"contract_sha256": task["contract_sha256"], "check_attempt": result["attempt"],
                  "artifact": result["artifact"], "destination": profile["delivery"]}
        try:
            previous = self._latest_event(task, "TRUST_DELIVERY_STARTED", "DELIVERED")
            if previous.get("action") != "TRUST_DELIVERY_STARTED" or previous["details"] != intent:
                require(self._trust_file(profile["delivery"], missing_ok=True) is None,
                        "delivery destination already exists; use an approved fresh destination or clear the collision")
                self._save(task, "TRUST_DELIVERY_STARTED", **intent)
            context = () if profile["version"] == 1 else (profile["task_class"], profile["input"])
            destination = driver.deliver_local(self.project_root, *context, profile["artifact"], profile["delivery"],
                                               result["artifact"])
            require(destination == {**result["artifact"], "path": profile["delivery"]},
                    "published destination does not match the checked artifact")
        except (GateError, driver.TrustError, OSError, KeyboardInterrupt) as error:
            reason = str(error) or "delivery interrupted"
            task["state"] = "BLOCKED"
            task["block"] = {"kind": "trust_delivery", "from": "VERIFIED", "reason": reason}
            return self._save(task, "TRUST_DELIVERY_BLOCKED", reason=reason)
        task["state"] = "DELIVERED"
        return self._save(task, "DELIVERED", mechanism="local-file", file=destination, **intent)

    @staticmethod
    def _invalidate(package, issue):
        package["review"] = None
        if issue in {"artifact", "brief"}:
            package.update(artifact=None, artifacts=[])
            package.pop("collected_brief_id", None)

    @serialized
    def retry(self, task_id, wp):
        task = self._load(task_id)
        package = self._package(task, wp)
        block = task["block"] or {}
        stale = self._stale(task)
        if task["state"] in {"BLOCKED", "INCONCLUSIVE"} and block == {"kind": "review", "wp": wp}:
            package.update(worker=None, handoff_ref=None)
            self._invalidate(package, "artifact")
            task["block"] = None
        else:
            require(task["state"] in ACTIVE and wp in stale, "retry requires failed review or stale active evidence")
            self._invalidate(package, stale[wp])
        task["state"] = self._derived(task)
        return self._save(task, "RETRY_REQUESTED", wp=wp)

    @serialized
    def block(self, task_id, reason):
        task = self._load(task_id)
        require(task["state"] in ACTIVE and nonblank(reason), "block requires active task and reason")
        task["block"] = {"kind": "external", "reason": reason, "from": task["state"]}
        task["state"] = "BLOCKED"
        return self._save(task, "BLOCKED", reason=reason)

    @serialized
    def resume(self, task_id):
        task = self._load(task_id)
        block = task["block"] or {}
        require(task["state"] == "BLOCKED" and block.get("kind") in {"external", "trust_check", "trust_delivery"},
                "resume requires an execution block; use retry after review failure")
        if "trust" in task:
            self._require_trust_runtime(task)
            if block["kind"] == "trust_check":
                self._require_check_budget(task)
            if block["kind"] == "trust_delivery":
                self._require_trust_acceptance(task)
        task["state"] = block["from"]
        task["block"] = None
        return self._save(task, "RESUMED", previous_block=block)

    @serialized
    def reopen(self, task_id, reason):
        task = self._load(task_id)
        stale = self._stale(task)
        if "trust" in task:
            delivery_block = task["state"] == "BLOCKED" and task["block"]["kind"] == "trust_delivery"
            require((task["state"] in {"VERIFIED", "DELIVERED"} or delivery_block) and nonblank(reason),
                    "trust reopen requires VERIFIED or DELIVERED and a reason")
            issues = self._trust_issues(task)
            require(stale or issues, "reopen requires stale trust evidence or delivery")
            self._require_trust_runtime(task)
            for package in task["work_packages"]:
                self._invalidate(package, stale.get(package["id"]))
            task["state"] = self._derived(task)
            task["block"] = None
            return self._save(task, "REOPENED", reason=reason, stale=stale, trust_issues=issues)
        require(task["state"] == "COMPLETED" and nonblank(reason), "reopen requires COMPLETED and reason")
        require(stale, "reopen requires stale artifacts or evidence")
        for wp, issue in stale.items():
            self._invalidate(self._package(task, wp), issue)
        task["state"] = self._derived(task)
        return self._save(task, "REOPENED", reason=reason, stale=stale)

    @serialized
    def stop(self, task_id, outcome, reason):
        task = self._load(task_id)
        require(task["state"] not in TERMINAL and outcome in {"FAILED", "INCONCLUSIVE"} and nonblank(reason),
                "stop requires nonterminal task, FAILED/INCONCLUSIVE and reason")
        task["state"] = outcome
        task["block"] = None
        return self._save(task, "STOPPED", reason=reason)

    def status(self, task_id):
        task = self._load(task_id)
        task["stale_packages"] = self._stale(task)
        if "trust" in task:
            task["trust_issues"] = self._trust_issues(task)
        task["effective_state"] = (
            "VERIFYING" if (
                task["state"] == "COMPLETED" and task["stale_packages"]
                or task["state"] in {"VERIFIED", "DELIVERED"} and "acceptance" in task.get("trust_issues", {})
            ) else task["state"]
        )
        if task["state"] == "DELIVERED" and "delivery" in task["trust_issues"]:
            task["effective_state"] = "VERIFIED"
        return task

    def _trust_issues(self, task):
        try:
            if task["state"] in {"VERIFIED", "DELIVERED"} or (task["block"] or {}).get("kind") == "trust_delivery":
                self._require_trust_acceptance(task)
            else:
                self._require_trust_check(task)
        except (GateError, OSError, KeyError, TypeError, ValueError) as error:
            return {"acceptance": str(error)}
        if task["state"] == "DELIVERED":
            try:
                self._require_delivery(task)
            except (GateError, OSError, KeyError, TypeError, ValueError) as error:
                return {"delivery": str(error)}
        return {}

    def list_tasks(self):
        return [self.status(path.stem) for path in sorted(self.store.glob("TASK-*.json"))]


def main(argv=None, *, project_root=None):
    argv = sys.argv[1:] if argv is None else argv
    parser = argparse.ArgumentParser(description=__doc__)
    default_store = Path(__file__).resolve().parents[1] / ".state" / "tasks"
    parser.add_argument("--store", default=default_store, help="task directory (default: harness/.state/tasks)")
    parser.add_argument("--project-root", type=Path, default=project_root,
                        help="workspace root for trust paths (default: local harness project)")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("create").add_argument("--spec", required=True)
    commands.add_parser("list")
    commands.add_parser("qualified-profiles", help="list the machine-qualified acceptance profiles")
    for name in ("start", "complete", "status", "audit", "resume"):
        sub = commands.add_parser(name)
        sub.add_argument("id")
        if name == "complete":
            sub.add_argument("--actor", help="required for qualified trust tasks")
    for name in ("run-check", "deliver"):
        sub = commands.add_parser(name)
        sub.add_argument("id")
        sub.add_argument("--actor", required=True)
        if name == "run-check":
            sub.add_argument("check_id")
    for name in ("brief", "assign", "delegate", "handoff", "collect", "begin-review", "review", "retry",
                 "dispatch-plan", "routing-receipt", "question", "resolve-question", "ack-brief"):
        sub = commands.add_parser(name)
        sub.add_argument("id")
        sub.add_argument("wp")
        if name in {"assign", "delegate", "handoff"}:
            sub.add_argument("--worker", required=True)
        if name in {"delegate", "handoff"}:
            sub.add_argument("--ref", required=True)
        if name == "handoff":
            sub.add_argument("--reason", required=True)
        if name in {"delegate", "handoff", "review", "dispatch-plan", "routing-receipt"}:
            sub.add_argument("--actor", required=name in {"handoff", "dispatch-plan", "routing-receipt"})
        if name in {"question", "resolve-question", "ack-brief"}:
            sub.add_argument("--actor", required=True, help="declared local room member address")
        if name in {"collect", "review", "resolve-question", "ack-brief"}:
            sub.add_argument("--brief-id", required=name in {"resolve-question", "ack-brief"})
        if name in {"question", "resolve-question"}:
            sub.add_argument("--payload", type=Path, required=True, help="structured JSON input")
        if name == "question":
            sub.add_argument("--key", required=True, help="stable idempotency key for this question")
        if name == "resolve-question":
            sub.add_argument("--question-id", required=True)
        if name == "ack-brief":
            sub.add_argument("--note", required=True, help="readback of the operative brief")
        if name in {"delegate", "handoff", "review"}:
            sub.add_argument("--routing-id")
        if name in {"dispatch-plan", "routing-receipt"}:
            sub.add_argument("--kind", choices=("worker", "verifier"), default="worker")
            sub.add_argument("--native-role", choices=sorted(FEI_ROLES | {"worker"}), default="worker")
        if name == "routing-receipt":
            sub.add_argument("--receipt", type=Path, required=True)
        if name == "collect":
            sub.add_argument("--file", action="append", required=True)
        if name == "review":
            sub.add_argument("--reviewer", required=True)
            sub.add_argument("--verdict", choices=VERDICTS, required=True)
            sub.add_argument("--evidence", required=True)
            sub.add_argument("--level", choices=LEVELS, required=True)
    for name in ("room-create", "room-register", "room-post", "room-read"):
        sub = commands.add_parser(name)
        sub.add_argument("id")
        sub.add_argument("--actor", required=True, help="declared local room member address")
        if name == "room-register":
            sub.add_argument("--routing-id", required=True)
        if name == "room-post":
            sub.add_argument("--kind", choices=ROOM_KINDS, required=True)
            sub.add_argument("--topic", required=True)
            sub.add_argument("--text", required=True)
            sub.add_argument("--key", required=True, help="stable idempotency key for this actor and event")
            sub.add_argument("--recipient")
            sub.add_argument("--ref", dest="refs", action="append", default=[])
            sub.add_argument("--reply-to", help="event ID of the directed question this answer replies to")
        if name == "room-read":
            sub.add_argument("--after", type=int, default=0, help="last processed room sequence")
    for name in ("block", "reopen", "stop", "approve"):
        sub = commands.add_parser(name)
        sub.add_argument("id")
        if name == "approve":
            sub.add_argument("--gate", required=True)
            sub.add_argument("--by", required=True)
        else:
            sub.add_argument("--reason", required=True)
        if name == "stop":
            sub.add_argument("--outcome", choices=("FAILED", "INCONCLUSIVE"), required=True)
    args = parser.parse_args(argv)
    ledger = Ledger(args.store, args.project_root)
    try:
        values = vars(args).copy()
        command = values.pop("command").replace("-", "_")
        values.pop("store")
        values.pop("project_root")
        if command == "qualified_profiles":
            profiles = {"release-inventory": {"trust_version": 1, "suffix": "json",
                                              "required_level": "FUNCTIONALLY_VERIFIED"}}
            profiles.update({name: {"trust_version": 2, "suffix": suffix, "required_level": level}
                             for name, (suffix, _, level) in trust_driver({"version": 2}).PROFILES.items()})
            print(json.dumps(profiles, indent=2))
            return 0
        if command == "list":
            entries = []
            for record in sorted(ledger.store.glob("TASK-*.json")):
                task = ledger._load(record.stem)
                legacy = legacy_ledger(task)
                if legacy:
                    observed = subprocess.run(legacy_command(legacy, ledger, ["status", task["id"]]),
                                              capture_output=True, check=False)
                    require(observed.returncode == 0, observed.stderr.decode("utf-8", "replace").strip())
                    task = json.loads(observed.stdout)
                else:
                    task = ledger.status(task["id"])
                entries.append({key: task[key] for key in ("id", "objective", "effective_state", "stale_packages")})
            print(json.dumps(entries, ensure_ascii=False, indent=2))
            return 0
        if command == "create":
            result = ledger.create(json.loads(Path(values["spec"]).read_text(encoding="utf-8")))
        else:
            values["task_id"] = values.pop("id")
            legacy = legacy_ledger(ledger._load(values["task_id"]))
            if legacy:
                # Supply the same project and store explicitly to the original parser.
                return subprocess.run(legacy_command(legacy, ledger, argv), check=False).returncode
            if command == "collect":
                values["filepath"] = values.pop("file")
            if command == "routing_receipt":
                values["receipt"] = json.loads(values["receipt"].read_text(encoding="utf-8"))
            if command in {"question", "resolve_question"}:
                values["payload"] = json.loads(values["payload"].read_text(encoding="utf-8"))
            result = getattr(ledger, "status" if command == "audit" else command)(**values)
        if command == "brief":
            print(result)
            return 0
        if command.startswith("room_") or command in {"dispatch_plan", "routing_receipt", "question",
                                                       "resolve_question", "ack_brief"}:
            output = result
        elif command == "status":
            output = {**result, "task_id": result["id"]}
        elif command == "audit":
            output = {"task_id": result["id"], "effective_state": result["effective_state"],
                      "stale_packages": result["stale_packages"], "events": result["events"]}
            if "trust" in result:
                output.update(state=result["state"], trust_issues=result["trust_issues"], block=result["block"])
        else:
            output = {"task_id": result["id"], "state": result["state"], "scope_id": result["scope_id"]}
            if command in {"run_check", "deliver"} and result["state"] == "BLOCKED":
                output["reason"] = result["block"]["reason"]
            if command == "deliver" and result["state"] == "DELIVERED":
                output["delivery"] = ledger._latest_event(result, "DELIVERED")["details"]["file"]
        print(json.dumps(output, ensure_ascii=False, indent=2))
        if command == "audit" and (result["stale_packages"] or result.get("trust_issues")
                                   or ("trust" in result and result["state"] == "BLOCKED")):
            return 2
        if command in {"run_check", "deliver"} and result["state"] == "BLOCKED":
            return 2
        if command == "routing_receipt" and result["status"] == "MISMATCH":
            return 2
        return 0
    except (GateError, OSError, ValueError, KeyError, TypeError) as error:
        print(f"GATE REJECTED: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
