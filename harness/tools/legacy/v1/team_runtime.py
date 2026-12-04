"""Validate team planning, native routing evidence, and local room records."""

from __future__ import annotations

import html
import json
from pathlib import Path
import re

from model_policy import model_family

FEI_ROLES = {"execution_worker", "evidence_explorer", "independent_verifier"}
ROOM_KINDS = ("observation", "status", "question", "answer", "decision", "dispatch")
BRIEF_FIELDS = {
    "evidence": ("Evidence and open questions", ("status", "source", "claim")),
    "rationale": ("Decisions and rationale", ()),
    "inputs": ("Inputs and interfaces", ("ref", "interface")),
    "dependencies": ("Dependencies", ("package", "requires")),
    "tools": ("Tools for this package", ()),
    "skills": ("Skill references (check availability before use)", ("name", "path", "use")),
    "method": ("Execution sequence", ()),
    "edge_cases": ("Edge cases", ()),
    "outputs": ("Artifact contents", ("artifact", "contents")),
    "checks": ("Acceptance runs", ("command", "expected", "evidence")),
    "stop_when": ("Stop conditions", ()),
    "escalate_when": ("Escalate to the COS when", ()),
    "report": ("Return to the COS", ()),
}
EMPTY_BRIEF_FIELDS = {"dependencies", "skills"}
EVIDENCE_STATES = {"fact", "decision", "hypothesis", "unknown"}
PROFILE_FIELDS = {
    "capabilities": ("Required capabilities and preflight checks", ("requirement", "check")),
    "skill_discovery": ("Skill discovery requests", ("name", "lookup", "use")),
    "working_stance": ("Working stance", ()),
    "frameworks": ("Methods and decision frameworks", ("name", "use")),
    "decision_boundaries": ("Decision boundaries", ("delegated", "escalate")),
}


class GateError(Exception):
    pass


def nonblank(value):
    return isinstance(value, str) and bool(value.strip())


def require(condition, message):
    if not condition:
        raise GateError(message)


def fields_match(value, required, optional=()):
    return isinstance(value, dict) and set(required) <= value.keys() <= set(required) | set(optional)


def text_entries(values, label, keys=(), *, allow_empty=False):
    require(isinstance(values, list) and (values or allow_empty), f"{label} must be a list with concrete entries")
    for item in values:
        if keys:
            require(fields_match(item, keys) and all(map(nonblank, item.values())),
                    f"{label} entries require {', '.join(keys)}")
        else:
            require(nonblank(item), f"{label} entries must be nonempty text")


def validate_evidence(items):
    require(all(item["status"] in EVIDENCE_STATES for item in items),
            "brief_plan evidence status must be fact, decision, hypothesis, or unknown")


def validate_brief(plan):
    require(fields_match(plan, {"use", *BRIEF_FIELDS}, {"worker_profile"}),
            "brief_plan requires use and every field in the planning schema")
    require(nonblank(plan["use"]), "brief_plan use must be nonempty text")
    for field, (_, keys) in BRIEF_FIELDS.items():
        text_entries(plan[field], f"brief_plan {field}", keys, allow_empty=field in EMPTY_BRIEF_FIELDS)
    validate_evidence(plan["evidence"])
    if "worker_profile" in plan:
        profile = plan["worker_profile"]
        require(fields_match(profile, PROFILE_FIELDS), "worker_profile requires every capability profile field")
        for field, (_, keys) in PROFILE_FIELDS.items():
            text_entries(profile[field], f"worker_profile {field}", keys, allow_empty=field == "skill_discovery")


def validate_question(payload):
    require(fields_match(payload, {"question", "blocking", "evidence", "options", "impact"}),
            "question requires question, blocking, evidence, options, and impact")
    require(type(payload["blocking"]) is bool and all(nonblank(payload[key]) for key in ("question", "impact")),
            "question and impact must be nonempty text and blocking must be boolean")
    text_entries(payload["evidence"], "question evidence", ("status", "source", "claim"))
    validate_evidence(payload["evidence"])
    text_entries(payload["options"], "question options", ("id", "approach", "tradeoff"))
    ids = [option["id"] for option in payload["options"]]
    require(len(ids) == len(set(ids)), "question options require unique IDs")


def validate_resolution(payload, question):
    require(fields_match(payload, {"selected_option", "answer", "rationale", "instructions", "scope"}),
            "resolution requires selected_option, answer, rationale, scope, and instructions; contract fields are frozen")
    require(payload["scope"] == "within_scope", "scope changes require user authorization and a linked contract")
    require(all(nonblank(payload[key]) for key in ("selected_option", "answer", "rationale")),
            "resolution requires nonempty selected_option, answer, and rationale")
    require(any(option["id"] == payload["selected_option"] for option in question["payload"]["options"]),
            "selected_option must match an option on the question")
    text_entries(payload["instructions"], "resolution instructions", ("kind", "text"))
    require(all(item["kind"] in {"method", "evidence", "constraint"} for item in payload["instructions"]),
            "instruction kind must be method, evidence, or constraint within the frozen contract")


def validate_dependencies(packages):
    remaining = {}
    for package in packages:
        refs = [item["package"] for item in package.get("brief_plan", {}).get("dependencies", [])]
        require(len(set(refs)) == len(refs), "duplicate dependency in brief_plan")
        remaining[package["id"]] = set(refs)
    require(all(refs <= remaining.keys() for refs in remaining.values()),
            "brief_plan dependency references an unknown package")
    while remaining:
        ready = {wp for wp, refs in remaining.items() if not refs}
        require(ready, "brief_plan dependencies contain a cycle")
        remaining = {wp: refs - ready for wp, refs in remaining.items() if wp not in ready}


def brief_sections(plan):
    sections = [f"Intended use\n{plan['use']}"]
    groups = [(plan, BRIEF_FIELDS)]
    if "worker_profile" in plan:
        groups.append((plan["worker_profile"], PROFILE_FIELDS))
    for values, fields in groups:
        for field, (heading, keys) in fields.items():
            lines = [" · ".join(f"{key} {entry[key]}" for key in keys) if keys else entry for entry in values[field]]
            prefix = [f"{i}." for i in range(1, len(lines) + 1)] if field == "method" else ["-"] * len(lines)
            sections.append(f"{heading}\n" + ("\n".join(f"{marker} {line}" for marker, line in zip(prefix, lines))
                                                or "(none recorded)"))
    return sections


def source_location(locator):
    require(nonblank(locator), "native source locator must be an absolute JSONL path followed by :line")
    path, _, line = locator.rpartition(":")
    source = Path(path)
    require(source.is_absolute() and source.suffix == ".jsonl" and bool(re.fullmatch(r"[1-9][0-9]*", line)),
            "native source locator must be an absolute JSONL path followed by :line")
    return source, int(line)


def rollout_rows(source, through):
    with source.open(encoding="utf-8") as stream:
        rows = []
        for i, line in enumerate(stream, 1):
            if i > through:
                break
            rows.append(json.loads(line))
    require(len(rows) == through, f"native source has no line {through}: {source}")
    return rows


def native_spawn(locator, actor, native_id, invocation):
    source, line = source_location(locator)
    rows = rollout_rows(source, line)
    session, spawn = rows[0], rows[-1]
    payload = spawn.get("payload", {})
    require(session.get("type") == "session_meta" and nonblank(session["payload"].get("id")),
            "native source must begin with session metadata")
    require(spawn.get("type") == "response_item" and payload.get("type") == "function_call"
            and payload.get("name") == "spawn_agent" and payload.get("namespace") == "collaboration"
            and nonblank(payload.get("call_id")), "native source must identify an actual spawn call")
    arguments = json.loads(payload["arguments"])
    require(all(arguments.get(key) == value for key, value in invocation.items()),
            "native invocation does not match the explicit dispatch plan")
    task_name = arguments.get("task_name")
    require(nonblank(task_name) and actor == f"/root/{task_name}", "native spawn task name does not match actor")
    last_turn = next((row["payload"] for row in reversed(rows) if row.get("type") == "turn_context"), {})
    with source.open(encoding="utf-8") as stream:
        for i, raw in enumerate(stream, 1):
            if i <= line:
                continue
            row = json.loads(raw)
            if row.get("type") == "turn_context":
                break
            event = row.get("payload", {})
            item = event.get("item", {})
            if (row.get("type") == "event_msg" and event.get("type") == "item_completed"
                    and item.get("type") == "SubAgentActivity" and item.get("kind") == "started"
                    and item.get("id") == payload["call_id"]):
                require(item.get("agent_thread_id") == native_id and item.get("agent_path") == actor
                        and nonblank(last_turn.get("turn_id")) and event.get("turn_id") == last_turn["turn_id"],
                        "native spawn outcome does not match the thread, actor, and parent turn")
                return source, session["payload"]["id"], last_turn["turn_id"], item
    raise GateError("native spawn outcome is unavailable for this call")


def observed_turn(record, native_id, *, actor=None, parent_id=None, parent_turn=None):
    source, line = source_location(record["source"])
    rows = rollout_rows(source, line)
    session, turn = rows[0], rows[-1]
    meta = session.get("payload", {})
    context = turn.get("payload", {})
    require(session.get("type") == "session_meta" and meta.get("id") == native_id,
            "native selection source does not match the linked session")
    own_turn = context.get("turn_id")
    root_turn = context.get("root_turn_id")
    require(turn.get("type") == "turn_context" and nonblank(own_turn) and nonblank(root_turn),
            "selection source must be an actual runtime turn context")
    require(context.get("model") == record["model"], "reported model conflicts with runtime turn context")
    starts = [row["payload"] for row in rows if row.get("type") == "event_msg"
              and row.get("payload", {}).get("type") == "task_started"]
    if actor:
        require(meta.get("parent_thread_id") == parent_id and meta.get("agent_path") == actor,
                "child session does not match the native parent and actor")
        own = next((item for item in starts if item.get("turn_id") != item.get("root_turn_id")), {})
        require(own_turn != root_turn and root_turn == parent_turn and own.get("turn_id") == own_turn,
                "selection must identify the child's first own runtime turn")
    else:
        require(own_turn == root_turn and not meta.get("parent_thread_id"),
                "orchestrator selection must identify a root runtime turn")
    return source, own_turn, context.get("effort")


def validate_route_evidence(receipt, plan):
    required = {"plan_id", "actor", "native_id", "native_source", "invocation"}
    optional = {"selection", "orchestrator_selection", "configuration"}
    require(isinstance(receipt, dict) and required <= receipt.keys() <= required | optional,
            "routing receipt fields do not match the schema")
    require(all(nonblank(receipt[key]) for key in required - {"invocation"}),
            "routing receipt requires a plan, actor, native ID, and native source")
    require(receipt["plan_id"] == plan["plan_id"] and receipt["invocation"] == plan["invocation"],
            "routing receipt must match the current dispatch plan and invocation")
    orchestrator_model = plan["orchestrator_model"]
    worker_model = plan["invocation"]["model"]
    require(model_family(orchestrator_model) == "astra" and model_family(worker_model) == "sol",
            "routing plan must identify concrete Astra and Sol models")
    for label in optional & receipt.keys():
        record = receipt[label]
        require(isinstance(record, dict) and record.keys() == {"model", "source"} and all(map(nonblank, record.values())),
                f"routing receipt {label} requires model and source")
    source, parent, spawn_turn, spawned = native_spawn(
        receipt["native_source"], receipt["actor"], receipt["native_id"], plan["invocation"],
    )
    disagreements = []
    if spawned.get("model") and spawned["model"] != worker_model:
        disagreements.append(f"native spawn activity reports a model other than planned Sol model {worker_model}")
    if "orchestrator_selection" in receipt:
        root_source, root_turn, _ = observed_turn(receipt["orchestrator_selection"], parent)
        require(root_source.samefile(source) and root_turn == spawn_turn,
                "orchestrator selection must be the root turn that made the native spawn call")
        if receipt["orchestrator_selection"]["model"] != orchestrator_model:
            disagreements.append(f"orchestrator selected a model other than planned Astra model {orchestrator_model}")
    if "selection" in receipt:
        _, _, effort = observed_turn(receipt["selection"], receipt["native_id"],
                                    actor=receipt["actor"], parent_id=parent, parent_turn=spawn_turn)
        if receipt["selection"]["model"] != worker_model:
            disagreements.append(f"worker selected a model other than planned Sol model {worker_model}")
        if effort != plan["invocation"]["reasoning_effort"]:
            disagreements.append("worker runtime reasoning effort differs from the dispatch plan")
    if disagreements:
        return "MISMATCH", disagreements
    if "selection" in receipt and "orchestrator_selection" in receipt:
        return "VERIFIED", []
    return "UNKNOWN", ["The receipt is missing root or worker runtime model evidence."]


def registered_actor(room, actor):
    require(nonblank(actor) and actor.strip() in room["members"], "actor is not registered in the team room")
    return actor.strip()


def _chat_text(value):
    """Render a single line of room text without interpreting its markup."""
    text = " ".join(str(value).splitlines())
    return re.sub(r"([\\`*_{}\[\]#!|~])", r"\\\1", html.escape(text, quote=False))


def _chat_message(event):
    dialogue = event.get("dialogue")
    kind = event["kind"]
    label = kind.capitalize()
    if dialogue:
        label = {"question": "Brief question", "decision": "COS decision", "status": "Brief readback"}[kind]
    elif kind == "decision":
        label = "COS decision · readback untracked"
    actor = _chat_text(event["actor"])
    if event["recipient"]:
        actor += f" → {_chat_text(event['recipient'])}"
    lines = [f"### {event['seq']}. {label} · {actor} · {_chat_text(event['topic'])}", "",
             f"`{event['event_id']}` · {event['at']}", ""]
    lines.extend(f"> {_chat_text(line)}" for line in event["text"].splitlines())
    details = []
    if "reply_to" in event:
        details.append(f"Reply to `{event['reply_to']}`")
    if dialogue:
        if kind == "question":
            payload = dialogue["payload"]
            constraint = "Blocking" if payload["blocking"] else "Nonblocking"
            details.extend((f"{constraint} question `{dialogue['question_id']}`",
                            f"Impact · {_chat_text(payload['impact'])}"))
            details.extend(f"Evidence · {_chat_text(item['status'])} · {_chat_text(item['claim'])}"
                           f" ({_chat_text(item['source'])})" for item in payload["evidence"])
            details.extend(f"Option {_chat_text(item['id'])} · {_chat_text(item['approach'])}"
                           f" Tradeoff · {_chat_text(item['tradeoff'])}" for item in payload["options"])
        elif kind == "decision":
            payload = dialogue["payload"]
            details.extend((f"Question `{dialogue['question_id']}` · Revised brief `{dialogue['brief_id']}`",
                            f"Selected option · {_chat_text(payload['selected_option'])}",
                            f"Rationale · {_chat_text(payload['rationale'])}"))
            details.extend(f"{_chat_text(item['kind']).capitalize()} · {_chat_text(item['text'])}"
                           for item in payload["instructions"])
        elif kind == "status":
            details.append(f"Acknowledged brief `{dialogue['brief_id']}` · attempt {dialogue['attempt']}")
    if event["refs"]:
        details.append("References · " + " · ".join(map(_chat_text, event["refs"])))
    if details:
        lines.extend(["", *(f"- {detail}" for detail in details)])
    return lines


def _chat_waits(task, events, readbacks):
    questions = {question["question_id"]: question for package in task["work_packages"]
                 for question in package.get("dialogue", {}).get("questions", {}).values()}
    answered = {event["reply_to"] for event in events if event.get("reply_to")}
    cos = task.get("orchestrator", "").strip()
    waiting = []
    for event in events:
        if event["kind"] != "question" or not event["recipient"] or event["actor"] == event["recipient"]:
            continue
        actor = _chat_text(event["actor"])
        target = _chat_text(event["recipient"])
        event_id = event["event_id"]
        if event.get("dialogue"):
            question_id = event["dialogue"]["question_id"]
            if questions[question_id]["status"] != "OPEN":
                continue
            if event["actor"] == cos and event_id not in answered:
                waiting.append(f"{target} owes requested input to {actor} for `{question_id}` (`{event_id}`).")
            waiting.append(f"COS {_chat_text(cos)} owes a decision for `{question_id}` ({_chat_text(event['topic'])}).")
        elif event_id not in answered:
            waiting.append(f"{target} owes a linked reply to {actor} for `{event_id}` ({_chat_text(event['topic'])}).")
    for wp, brief_id, worker in readbacks:
        if worker:
            waiting.append(f"{_chat_text(worker)} owes a brief readback to COS for {wp} (`{brief_id}`).")
        else:
            waiting.append(f"{wp} needs a brief readback after assignment (`{brief_id}`).")
    return waiting


def render_team_chat(task, readbacks, *, terminal):
    """Build a deterministic, human-readable view of the room and current dialogue state."""
    room = task.get("room", {})
    events = room.get("events", [])
    lines = [f"# Team chat · {task['id']}", "", f"**Task state** · {task['state']}  ",
             f"**Room cursor** · {len(events)}", "",
             "This file updates from recorded room activity. Record native exchanges in the room to include them here.", ""]
    if not room:
        lines.append("Room has not opened.")
        return "\n".join(lines) + "\n"
    waiting = _chat_waits(task, events, readbacks)
    heading = "Unresolved at room close" if terminal else "Waiting for replies and readbacks"
    lines.extend((f"## {heading}", ""))
    if waiting:
        lines.extend(f"- {entry}" for entry in waiting)
    else:
        lines.append("No recorded waits.")
    lines.extend(("", "## Conversation", ""))
    if events:
        for event in events:
            lines.extend(_chat_message(event))
            lines.append("")
    else:
        lines.append("No room messages yet.")
    return "\n".join(lines).rstrip() + "\n"
