#!/usr/bin/env python3
"""Persist task contracts and enforce local acceptance transitions."""

from __future__ import annotations

import argparse
from datetime import datetime, timezone
import fcntl
from functools import wraps
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
from uuid import uuid4

from claude_observation import (
    capture_observation, concrete_model, is_session_id, read_observation, validate_route_evidence,
)
from team_runtime import (
    FEI_ROLES, ROOM_KINDS, GateError, brief_sections, fields_match, nonblank,
    registered_actor, render_team_chat, require, validate_brief, validate_dependencies,
    validate_question, validate_resolution,
)

TASK_ID = re.compile(r"TASK-[A-F0-9]{10}")
PACKAGE_ID = re.compile(r"W[1-9][0-9]*")
LEVELS = ("STRUCTURAL_ONLY", "FUNCTIONALLY_VERIFIED", "SOURCE_VERIFIED", "INCONCLUSIVE")
VERDICTS = ("PASS", "FAIL", "INCONCLUSIVE")
TERMINAL = {"COMPLETED", "FAILED", "INCONCLUSIVE"}
ACTIVE = {"RUNNING", "DELEGATED", "COLLECTED", "VERIFYING"}
PROTOCOL = "claude-code-v1"
DEFAULT_WORKER_ROLE = "execution_worker"
AGENTS = {
    "execution_worker": "fei-worker",
    "evidence_explorer": "fei-explorer",
    "independent_verifier": "fei-verifier",
}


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


def validate_contract(spec):
    require(isinstance(spec, dict), "contract must be an object")
    for key in ("objective", "scope_lock"):
        require(nonblank(spec.get(key)), f"contract requires nonempty {key}")
    require(spec.get("team_protocol") == PROTOCOL, f"team_protocol must be {PROTOCOL}")
    require(all(nonblank(spec.get(key)) for key in ("orchestrator", "original_request")),
            "contract requires nonempty orchestrator and original_request")
    require(is_session_id(spec.get("orchestrator_session_id")),
            "orchestrator_session_id must be the actual Claude session UUID")
    selection = spec.get("model_selection")
    require(fields_match(selection, {"orchestrator", "worker"})
            and all(map(concrete_model, selection.values())),
            "model_selection requires concrete orchestrator and worker model IDs")
    if "scope_change" in spec:
        change = spec["scope_change"]
        require(fields_match(change, {"parent_task_id", "authorization_ref", "summary"})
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
            values = package.get(key)
            require(isinstance(values, list) and values and all(map(nonblank, values)),
                    f"package {key} must be a nonempty text list")
        require(package.get("role", DEFAULT_WORKER_ROLE) in FEI_ROLES - {"independent_verifier"},
                "work package requires an implementation or investigation role")
        require(package.get("model", selection["worker"]) == selection["worker"],
                "package model must equal the frozen worker model")
        require("brief_plan" in package, "package requires brief_plan")
        validate_brief(package["brief_plan"])
    validate_dependencies(packages)


def serialized(method):
    """Keep read/modify/write under one store lock across separate CLI processes."""
    @wraps(method)
    def run(self, *args, **kwargs):
        self.store.mkdir(parents=True, exist_ok=True, mode=0o700)
        with (self.store / ".lock").open("a") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            return method(self, *args, **kwargs)
    return run


class Ledger:
    def __init__(self, store):
        self.store = Path(store)

    def _path(self, task_id):
        require(bool(TASK_ID.fullmatch(task_id)), "invalid task ID")
        return self.store / f"{task_id}.json"

    def _load(self, task_id):
        path = self._path(task_id)
        require(path.is_file(), f"task not found: {task_id}")
        task = json.loads(path.read_text(encoding="utf-8"))
        contract = task["contract"]
        require(task.get("version") == 1 and task.get("team_protocol") == PROTOCOL and task.get("id") == task_id, "invalid ledger record")
        require(digest(contract) == task["contract_sha256"], "contract changed outside ledger")
        expected = {k: v for k, v in contract.items() if k != "work_packages"}
        require(all(task.get(k) == v for k, v in expected.items()), "contract fields changed outside ledger")
        require(task["approval_gates"] == contract.get("approval_gates", []),
                "approval gates changed outside ledger")
        require(task["scope_id"] == digest(contract["scope_lock"])[:16], "scope_lock changed outside ledger")
        require(task["state"] in ACTIVE | TERMINAL | {"CREATED", "BLOCKED"}, "invalid stored state")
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
        validate_contract(spec)
        if "scope_change" in spec:
            parent = self._load(spec["scope_change"]["parent_task_id"])
            require(parent["scope_lock"] != spec["scope_lock"], "linked scope change requires a different Scope Lock")
        # Preserve every source field in the contract digest. Keep only existing
        # public fields at the top level so input cannot replace runtime metadata.
        fields = ("objective", "original_request", "orchestrator", "scope_lock", "context", "tools", "risks",
                  "acceptance_criteria", "approval_gates", "team_protocol", "scope_change",
                  "orchestrator_session_id", "model_selection")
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
            "version": 1, "id": f"TASK-{uuid4().hex[:10].upper()}", "contract": contract,
            "contract_sha256": digest(contract), "scope_id": digest(spec["scope_lock"])[:16],
            "approval_gates": spec.get("approval_gates", []), "approvals": {},
            "state": "CREATED", "work_packages": packages, "events": [], "block": None,
        }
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
            worker_model = contract["model_selection"]["worker"]
        sections = [
            f"Work package {wp} for task {task['id']}",
            f"Scope ID {task['scope_id']}",
            f"Contract SHA-256 {task['contract_sha256']}",
            f"Orchestrator {contract.get('orchestrator', '(unspecified)')}",
            f"Requested role {package.get('role', DEFAULT_WORKER_ROLE)}",
            f"Requested model {worker_model}",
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

    def _dispatch_plan(self, task, package, actor, kind):
        actor = self._orchestrator(task, actor)
        require(task["state"] in ACTIVE, "dispatch planning requires an active task")
        require(kind in {"worker", "verifier"}, "invalid dispatch kind")
        role = package.get("role", DEFAULT_WORKER_ROLE) if kind == "worker" else "independent_verifier"
        self._require_dependencies(task, package)
        selection = task["model_selection"]
        plan = {
            "task_id": task["id"], "wp": package["id"], "actor": actor, "kind": kind, "role": role,
            "scope_id": task["scope_id"], "contract_sha256": task["contract_sha256"],
            "attempt": package["attempt"] + (not package["worker"]),
            "orchestrator_session_id": task["orchestrator_session_id"],
            "orchestrator_model": selection["orchestrator"],
            "invocation": {"agent": AGENTS[role], "model": selection["worker"],
                           "surface": "standalone Claude Code CLI session"},
        }
        if kind == "verifier":
            self._ready_for_review(task, package)
            require(all(map(current, package["artifacts"])), "worker artifact absent or modified")
            plan.update(brief_id=self._brief_id(task, package), collection_sha256=digest(package["artifacts"]))
        return {**plan, "plan_id": digest(plan)}

    def dispatch_plan(self, task_id, wp, actor, kind="worker"):
        task = self._load(task_id)
        package = self._package(task, wp)
        plan = self._dispatch_plan(task, package, actor, kind)
        if kind == "worker":
            plan["brief"] = self._render_brief(task, package)
        return plan

    @serialized
    def routing_receipt(self, task_id, wp, actor, receipt, kind="worker"):
        task = self._load(task_id)
        plan = self._dispatch_plan(task, self._package(task, wp), actor, kind)
        validate_route_evidence(receipt, plan)
        require(receipt["actor"].strip() == receipt["actor"]
                and receipt["actor"].casefold() != actor.casefold(),
                "routing requires a distinct, non-COS room actor")
        evidence_paths = {"orchestrator_evidence", "execution_evidence"} & receipt.keys()
        proof = {key: file_record(receipt[key]) for key in sorted(evidence_paths)}
        receipt = {**receipt, **{key: value["path"] for key, value in proof.items()}}
        # Read stable evidence again if source files changed during capture.
        status, reasons = validate_route_evidence(receipt, plan)
        require(all(map(current, proof.values())), "route observation changed while being ingested")
        routing_id = "ROUTE-" + digest([plan["plan_id"], receipt["native_id"]])[:20]
        routes = task.setdefault("routing", {})
        record = {"routing_id": routing_id, "plan": plan, "receipt": receipt, "status": status, "reasons": reasons,
                  "proof": proof}
        previous = routes.get(routing_id)
        if previous:
            require(all(receipt.get(key) == value for key, value in previous["receipt"].items())
                    and all(proof.get(key) == value for key, value in previous["proof"].items()),
                    "routing receipt can only add evidence to the same native invocation")
            if record == previous:
                return record
        for other in routes.values():
            old_receipt = other["receipt"]
            if old_receipt["native_id"] == receipt["native_id"]:
                require(old_receipt["actor"] == receipt["actor"], "native ID is already bound to another actor")
                require(other["plan"]["kind"] == kind, "native ID cannot switch contribution and review roles")
            if old_receipt["actor"].casefold() == receipt["actor"].casefold():
                require(old_receipt["actor"] == receipt["actor"] and other["plan"]["kind"] == kind,
                        "room actor cannot switch names or contribution and review roles")
        routes[routing_id] = record
        self._save(task, "ROUTING_RECORDED", wp=wp, routing_id=routing_id, status=status)
        return record

    @staticmethod
    def _route_current(record):
        return record.get("status") == "VERIFIED" and all(map(current, record["proof"].values()))

    def _routing_gate(self, task, package, actor, routing_id, member, kind, ref=None):
        record = task.get("routing", {}).get(routing_id, {})
        require(self._route_current(record), "operation requires verified and current routing for this package attempt")
        plan = self._dispatch_plan(task, package, actor, kind)
        require(record["plan"] == plan, "operation requires verified routing for this package attempt")
        receipt = record["receipt"]
        require(receipt["actor"] == member and (ref is None or receipt["native_id"] == ref),
                "routing receipt must match the native actor and handoff reference")
        info = self._room(task)["members"].get(member, {})
        require(info.get("native_id") == receipt["native_id"] and info.get("role") == plan["role"],
                "operation requires the verified room member to be registered")
        return record

    @staticmethod
    def _execution_proof(route, path):
        evidence = file_record(path)
        observed = read_observation(evidence["path"])
        ready = read_observation(route["receipt"]["execution_evidence"])
        require(observed["session_id"] == ready["session_id"] and observed["model"] == ready["model"],
                "execution evidence must match the registered session and observed model")
        require(observed["plan_id"] is None and observed["message_id"] != ready["message_id"],
                "execution evidence requires a different native assistant message from resumed execution")
        require(current(evidence), "execution observation changed while being ingested")
        return {**evidence, "message_id": observed["message_id"]}

    @staticmethod
    def _proof_current(proof):
        return current({key: value for key, value in proof.items() if key != "message_id"})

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
        require(self._route_current(record), "room registration requires verified and current native routing")
        plan = record["plan"]
        require(plan == self._dispatch_plan(task, self._package(task, plan["wp"]), actor, plan["kind"]),
                "room registration requires routing for the current package attempt")
        receipt = record["receipt"]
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
        require(task["state"] in ACTIVE | {"BLOCKED"}, "dialogue requires active or blocked work")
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
            require(prior["artifacts"] and all(map(current, prior["artifacts"])),
                    f"dependency {wp} requires current collected artifacts")
            self._require_collected_brief(task, prior)
            require(self._worker_evidence_current(task, prior), f"dependency {wp} has obsolete execution evidence")
            require(prior["dependency_manifest"] == self._dependency_manifest(task, prior),
                    f"dependency {wp} predates a changed input")

    def _dependency_manifest(self, task, package):
        manifest = {}
        for wp in sorted(self._upstream(task, package)):
            prior = self._package(task, wp)
            manifest[wp] = {"artifacts": prior["artifacts"], "brief_id": prior.get("collected_brief_id")}
        return manifest

    def _worker_evidence_current(self, task, package):
        routing = task["routing"].get(package["worker_routing_id"], {})
        execution = package.get("worker_execution")
        return self._route_current(routing) and (not execution or self._proof_current(execution))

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
            if package["worker"] and not self._worker_evidence_current(task, package):
                stale[package["id"]] = "worker-routing"
            elif package["artifacts"] and (
                package.get("collected_brief_id") != self._brief_id(task, package)
                or (package["review"] and package["review"].get("brief_id") != self._brief_id(task, package))
            ):
                stale[package["id"]] = "brief"
            elif any(not current(record) for record in package["artifacts"]):
                stale[package["id"]] = "artifact"
            elif package["review"] and (
                not current(package["review"]["proof"])
                or not self._route_current(task["routing"].get(package["review"]["routing_id"], {}))
                or not self._proof_current(package["review"]["execution"])
            ):
                stale[package["id"]] = "evidence"
        stale_inputs = {wp for wp, issue in stale.items() if issue in {"worker-routing", "brief", "artifact"}}
        for package in task["work_packages"]:
            if package["artifacts"] and package["id"] not in stale_inputs and (
                self._upstream(task, package) & stale_inputs
                or package["dependency_manifest"] != self._dependency_manifest(task, package)
            ):
                stale[package["id"]] = "dependency"
        return stale

    @serialized
    def start(self, task_id):
        task = self._load(task_id)
        require(task["state"] == "CREATED", "start requires CREATED")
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
        require(worker.casefold() != task["orchestrator"].strip().casefold(),
                "orchestrator cannot be a contributing worker")
        self._routing_gate(task, package, actor, routing_id, worker, "worker", ref)
        # Existing PASS reviews cannot remain independent if their reviewer
        # joins the contributing team before completion.
        require(not any(p["review"] and p["review"]["verdict"] == "PASS"
                        and p["review"]["reviewer"].casefold() == worker.casefold()
                        for p in task["work_packages"]),
                "an existing verifier cannot join the contributing team")
        previous_ref = package["handoff_ref"]
        package.update(worker=worker, handoff_ref=ref, worker_routing_id=routing_id,
                       attempt=package["attempt"] + (not replacement))
        task["state"] = self._derived(task)
        if replacement:
            return self._save(task, "HANDOFF_RECORDED", wp=wp, worker=worker, ref=ref,
                              previous_worker=previous, previous_ref=previous_ref, reason=reason,
                              routing_id=routing_id)
        return self._save(task, "DELEGATED", wp=wp, worker=worker, ref=ref,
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
    def collect(self, task_id, wp, filepath, brief_id, execution_evidence):
        task = self._load(task_id)
        require(task["state"] in ACTIVE, "collection requires an active task")
        package = self._package(task, wp)
        require(package["worker"] and not package["artifacts"], "collect requires assigned and uncollected work")
        self._require_no_blocking_questions(package)
        self._require_current_brief(task, package, brief_id)
        self._require_ack(task, package)
        self._require_dependencies(task, package)
        worker_route = task["routing"][package["worker_routing_id"]]
        require(self._route_current(worker_route), "worker routing evidence has changed")
        execution = self._execution_proof(worker_route, execution_evidence)
        self._require_fresh_execution(task, wp, "COLLECTED", execution)
        paths = [filepath] if isinstance(filepath, (str, Path)) else filepath
        artifacts = [file_record(path) for path in paths]
        require(artifacts and len({a["resolved_path"] for a in artifacts}) == len(artifacts),
                "collect requires distinct artifact files")
        for work in task["work_packages"]:
            if work["review"]:
                require_separate(work["review"]["proof"], artifacts)
        dependencies = self._dependency_manifest(task, package)
        package.update(artifact=artifacts[0], artifacts=artifacts, dependency_manifest=dependencies,
                       collected_brief_id=brief_id, worker_execution=execution)
        task["state"] = self._derived(task)
        return self._save(task, "COLLECTED", wp=wp, artifacts=artifacts, brief_id=brief_id, execution=execution,
                          dependencies=dependencies)

    @staticmethod
    def _require_fresh_execution(task, wp, action, execution):
        require(not any(
            event["action"] == action and event["details"]["wp"] == wp
            and event["details"]["execution"]["message_id"] == execution["message_id"]
            for event in task["events"]
        ), "resumed Claude execution evidence was already used in a previous attempt")

    def _ready_for_review(self, task, package):
        require(task["state"] in {"COLLECTED", "VERIFYING"} and package["artifacts"],
                "review requires all actual work packages collected")
        self._require_collected_brief(task, package)
        self._require_dependencies(task, package)
        require(self._worker_evidence_current(task, package), "worker execution evidence is obsolete")
        require(package["dependency_manifest"] == self._dependency_manifest(task, package),
                "collection predates a changed dependency; retry the package before review")

    @serialized
    def begin_review(self, task_id, wp):
        task = self._load(task_id)
        self._ready_for_review(task, self._package(task, wp))
        task["state"] = "VERIFYING"
        return self._save(task, "VERIFICATION_STARTED", wp=wp)

    @serialized
    def review(self, task_id, wp, reviewer, verdict, evidence, level, actor, routing_id,
               brief_id, execution_evidence):
        task = self._load(task_id)
        package = self._package(task, wp)
        self._ready_for_review(task, package)
        self._require_current_brief(task, package, brief_id)
        require(not package["review"], "review already recorded; invalidate or retry first")
        require(nonblank(reviewer), "reviewer must be nonempty text")
        reviewer = reviewer.strip()
        orchestrator = task["contract"].get("orchestrator")
        if orchestrator:
            require(reviewer.casefold() != orchestrator.strip().casefold(), "orchestrator cannot be a reviewer")
        contributor_ids = {p["worker"].casefold() for p in task["work_packages"] if p["worker"]}
        contributor_ids |= {e["details"]["worker"].casefold() for e in task["events"]
                            if e["action"] in {"DELEGATED", "HANDOFF_RECORDED"}}
        require(reviewer.casefold() not in contributor_ids,
                "reviewer must be distinct from contributing workers")
        route = self._routing_gate(task, package, actor, routing_id, reviewer, "verifier")
        execution = self._execution_proof(route, execution_evidence)
        self._require_fresh_execution(task, wp, "REVIEWED", execution)
        require(verdict in VERDICTS and level in LEVELS, "invalid verdict or level")
        require(verdict != "PASS" or satisfies(level, package["required_level"]),
                "verification level does not satisfy the package contract")
        require(all(current(a) for a in package["artifacts"]), "worker artifact absent or modified")
        proof = file_record(evidence)
        require_separate(proof, [execution, *route["proof"].values()])
        for work in task["work_packages"]:
            require_separate(proof, work["artifacts"])
        previous_proofs = [e["details"]["proof"] for e in task["events"] if e["action"] == "REVIEWED"
                           and e["details"]["wp"] == wp]
        require(all(proof["resolved_path"] != old["resolved_path"] and proof["sha256"] != old["sha256"]
                    for old in previous_proofs), "independent evidence already belongs to an earlier review")
        package["review"] = {
            "reviewer": reviewer, "verdict": verdict, "level": level,
            "evidence": proof["path"], "evidence_sha256": proof["sha256"], "proof": proof,
            "artifacts": package["artifacts"], "routing_id": routing_id,
            "brief_id": brief_id, "execution": execution,
        }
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

    @serialized
    def complete(self, task_id):
        task = self._load(task_id)
        require(task["state"] == "VERIFYING", "completion requires independent verification of collected work")
        artifacts = [artifact for package in task["work_packages"] for artifact in package["artifacts"]]
        for package in task["work_packages"]:
            self._require_collected_brief(task, package)
            review = package["review"]
            require(package["worker"] and package["artifacts"] and review
                    and review["verdict"] == "PASS" and review["artifacts"] == package["artifacts"]
                    and satisfies(review["level"], package["required_level"]),
                    f'{package["id"]} lacks a qualifying review of its artifacts')
            self._require_current_brief(task, package, review.get("brief_id"))
            require_separate(review["proof"], artifacts)
        stale = self._stale(task)
        require(not stale, f"files have changed or disappeared: {stale}")
        missing = sorted(set(task["approval_gates"]) - task["approvals"].keys())
        require(not missing, f"required approvals not recorded: {missing}")
        task["state"] = "COMPLETED"
        return self._save(task, "COMPLETED")

    @staticmethod
    def _invalidate(package, issue):
        package["review"] = None
        if issue in {"artifact", "brief", "worker-routing", "dependency"}:
            package.update(artifact=None, artifacts=[])
            package.pop("collected_brief_id", None)
            package.pop("worker_execution", None)
            package.pop("dependency_manifest", None)
        if issue == "worker-routing":
            package.update(worker=None, handoff_ref=None)
            package.pop("worker_routing_id", None)

    @serialized
    def retry(self, task_id, wp):
        task = self._load(task_id)
        package = self._package(task, wp)
        block = task["block"] or {}
        stale = self._stale(task)
        if task["state"] in {"BLOCKED", "INCONCLUSIVE"} and block == {"kind": "review", "wp": wp}:
            self._invalidate(package, "worker-routing")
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
        require(task["state"] == "BLOCKED" and block.get("kind") == "external",
                "resume requires an external block; use retry after review failure")
        task["state"] = block["from"]
        task["block"] = None
        return self._save(task, "RESUMED", previous_block=block)

    @serialized
    def reopen(self, task_id, reason):
        task = self._load(task_id)
        require(task["state"] == "COMPLETED" and nonblank(reason), "reopen requires COMPLETED and reason")
        stale = self._stale(task)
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
        task["effective_state"] = (
            "VERIFYING" if task["state"] == "COMPLETED" and task["stale_packages"] else task["state"]
        )
        return task

    def list_tasks(self):
        return [self.status(path.stem) for path in sorted(self.store.glob("TASK-*.json"))]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    default_store = Path(__file__).resolve().parents[1] / ".state" / "tasks"
    parser.add_argument("--store", default=default_store, help="task directory (default: fei-harness/.state/tasks)")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("create").add_argument("--spec", required=True)
    commands.add_parser("list")
    observation = commands.add_parser("capture-observation")
    observation.add_argument("source", type=Path)
    observation.add_argument("--session-id", required=True)
    observation.add_argument("--plan-id")
    for name in ("start", "complete", "status", "audit", "resume"):
        commands.add_parser(name).add_argument("id")
    for name in ("brief", "delegate", "handoff", "collect", "begin-review", "review", "retry",
                 "dispatch-plan", "routing-receipt", "question", "resolve-question", "ack-brief"):
        sub = commands.add_parser(name)
        sub.add_argument("id")
        sub.add_argument("wp")
        if name in {"delegate", "handoff"}:
            sub.add_argument("--worker", required=True)
        if name in {"delegate", "handoff"}:
            sub.add_argument("--ref", required=True)
        if name == "handoff":
            sub.add_argument("--reason", required=True)
        if name in {"delegate", "handoff", "review", "dispatch-plan", "routing-receipt"}:
            sub.add_argument("--actor", required=True)
        if name in {"question", "resolve-question", "ack-brief"}:
            sub.add_argument("--actor", required=True, help="declared local room member address")
        if name in {"collect", "review", "resolve-question", "ack-brief"}:
            sub.add_argument("--brief-id", required=True)
        if name in {"question", "resolve-question"}:
            sub.add_argument("--payload", type=Path, required=True, help="structured JSON input")
        if name == "question":
            sub.add_argument("--key", required=True, help="stable idempotency key for this question")
        if name == "resolve-question":
            sub.add_argument("--question-id", required=True)
        if name == "ack-brief":
            sub.add_argument("--note", required=True, help="readback of the operative brief")
        if name in {"delegate", "handoff", "review"}:
            sub.add_argument("--routing-id", required=True)
        if name in {"dispatch-plan", "routing-receipt"}:
            sub.add_argument("--kind", choices=("worker", "verifier"), default="worker")
        if name == "routing-receipt":
            sub.add_argument("--receipt", type=Path, required=True)
        if name in {"collect", "review"}:
            sub.add_argument("--execution-evidence", required=True)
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
    ledger = Ledger(args.store)
    try:
        values = vars(args).copy()
        command = values.pop("command").replace("-", "_")
        values.pop("store")
        if command == "capture_observation":
            print(json.dumps(capture_observation(**values), indent=2))
            return 0
        if command == "list":
            print(json.dumps([
                {key: task[key] for key in ("id", "objective", "effective_state", "stale_packages")}
                for task in ledger.list_tasks()
            ], ensure_ascii=False, indent=2))
            return 0
        if command == "create":
            result = ledger.create(json.loads(Path(values["spec"]).read_text(encoding="utf-8")))
        else:
            values["task_id"] = values.pop("id")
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
        else:
            output = {"task_id": result["id"], "state": result["state"], "scope_id": result["scope_id"]}
        print(json.dumps(output, ensure_ascii=False, indent=2))
        if command == "audit" and result["stale_packages"]:
            return 2
        if command == "routing_receipt" and result["status"] == "MISMATCH":
            return 2
        return 0
    except (GateError, OSError, ValueError, KeyError, TypeError) as error:
        print(f"GATE REJECTED: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
