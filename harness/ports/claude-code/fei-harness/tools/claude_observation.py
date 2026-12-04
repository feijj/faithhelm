"""Extract and compare native assistant metadata without retaining conversation text."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
from uuid import UUID

from team_runtime import fields_match, nonblank, require

FORMAT = "claude-code-observation-v1"
SOURCE_KINDS = {"stream-json", "local-transcript"}
PLAN_ID = re.compile(r"[a-f0-9]{64}")
MODEL_ID = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9._:@/-]*")
MODEL_ALIASES = {"default", "opus", "sonnet", "haiku", "opusplan"}


def is_session_id(value):
    if not nonblank(value):
        return False
    try:
        return str(UUID(value)) == value
    except ValueError:
        return False


def concrete_model(value):
    return (nonblank(value) and bool(MODEL_ID.fullmatch(value))
            and value.casefold() not in MODEL_ALIASES | {"synthetic"})


def capture_observation(source, session_id, plan_id=None):
    """Read a Claude Code stream or local transcript selected by the operator."""
    require(is_session_id(session_id), "expected a canonical Claude session UUID")
    require(plan_id is None or PLAN_ID.fullmatch(plan_id), "expected a dispatch plan SHA-256")
    observed = None
    with Path(source).open("rb") as stream:
        for line in stream:
            if not line.strip():
                continue
            try:
                event = json.loads(line)
            except ValueError as error:
                raise ValueError(f"invalid JSON line in Claude source: {source}") from error
            if not isinstance(event, dict) or event.get("type") != "assistant":
                continue
            if event.get("parent_tool_use_id") is not None or event.get("isSidechain"):
                continue
            source_kind = "stream-json" if "session_id" in event else "local-transcript"
            if event.get("session_id", event.get("sessionId")) != session_id:
                continue
            message = event.get("message")
            if not isinstance(message, dict) or not concrete_model(message.get("model")):
                continue
            if not nonblank(message.get("id")):
                continue
            if plan_id is not None:
                content = message.get("content", [])
                if not isinstance(content, list) or not any(
                    isinstance(block, dict) and block.get("type") == "text"
                    and nonblank(block.get("text")) and block["text"].strip() == f"FEI-ROUTE {plan_id}"
                    for block in content
                ):
                    continue
            observed = {
                "format": FORMAT,
                "source_kind": source_kind,
                "source_record_sha256": hashlib.sha256(line.rstrip(b"\r\n")).hexdigest(),
                "session_id": session_id,
                "message_id": message["id"],
                "model": message["model"],
                "plan_id": plan_id,
            }
    require(observed is not None, "no matching top-level Claude assistant event with native model metadata")
    return observed


def read_observation(path):
    value = json.loads(Path(path).read_text(encoding="utf-8"))
    require(fields_match(value, {"format", "source_kind", "source_record_sha256",
                                 "session_id", "message_id", "model", "plan_id"})
            and value["format"] == FORMAT and value["source_kind"] in SOURCE_KINDS
            and is_session_id(value["session_id"]) and nonblank(value["message_id"])
            and concrete_model(value["model"])
            and nonblank(value["source_record_sha256"]) and PLAN_ID.fullmatch(value["source_record_sha256"])
            and (value["plan_id"] is None or (nonblank(value["plan_id"]) and PLAN_ID.fullmatch(value["plan_id"]))),
            "invalid Claude observation record; use capture-observation on native output")
    return value


def validate_route_evidence(receipt, plan):
    required = {"plan_id", "actor", "native_id"}
    optional = {"orchestrator_evidence", "execution_evidence"}
    require(fields_match(receipt, required, optional) and all(map(nonblank, receipt.values())),
            "routing receipt requires plan_id, actor, native_id and optional evidence paths")
    require(receipt["plan_id"] == plan["plan_id"], "routing receipt does not match the current plan")
    require(is_session_id(receipt["native_id"]), "native_id must be a Claude session UUID")
    require(receipt["native_id"] != plan["orchestrator_session_id"], "COS and worker need distinct Claude sessions")
    reasons, missing = [], []
    for key, session, model, expected_plan, label in (
        ("orchestrator_evidence", plan["orchestrator_session_id"], plan["orchestrator_model"], None, "COS"),
        ("execution_evidence", receipt["native_id"], plan["invocation"]["model"], plan["plan_id"], plan["kind"]),
    ):
        if key not in receipt:
            missing.append(f"missing {label} observation")
            continue
        evidence = read_observation(receipt[key])
        if evidence["session_id"] != session:
            reasons.append(f"observed {label} session does not match")
        if evidence["model"] != model:
            reasons.append(f"observed {label} model does not match the frozen model")
        if evidence["plan_id"] != expected_plan:
            reasons.append(f"observed {label} readiness challenge does not match")
    if reasons:
        return "MISMATCH", reasons
    if missing:
        return "UNKNOWN", missing
    return "VERIFIED", []
