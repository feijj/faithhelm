"""Select concrete Astra and Sol model slugs from the local Codex catalog."""

from __future__ import annotations

import json
import os
from pathlib import Path
import re


FAMILIES = {"astra": "Astra", "sol": "Sol"}
MODEL_SLUG = re.compile(r"gpt-([0-9]+(?:\.[0-9]+)*)-(astra|sol)")


class ModelPolicyError(ValueError):
    pass


def model_family(slug: str) -> str | None:
    match = MODEL_SLUG.fullmatch(slug) if isinstance(slug, str) else None
    return match[2] if match else None


def resolve_models(*families: str, codex_home: Path | None = None) -> dict[str, str]:
    for family in families:
        if family not in FAMILIES:
            raise ModelPolicyError(f"unknown native Codex model family: {family}")
    if codex_home is None:
        codex_home = Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex")
    catalog = Path(codex_home).expanduser() / "models_cache.json"
    try:
        payload = json.loads(catalog.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ModelPolicyError(f"cannot read native Codex model catalog {catalog}: {error}") from error
    if not isinstance(payload, dict) or not isinstance(payload.get("models"), list):
        raise ModelPolicyError(f"native Codex model catalog {catalog} must contain a models list")

    visible = {family: [] for family in families}
    for entry in payload["models"]:
        if not isinstance(entry, dict) or entry.get("visibility") != "list":
            continue
        slug = entry.get("slug")
        match = MODEL_SLUG.fullmatch(slug) if isinstance(slug, str) else None
        if match and match[2] in visible:
            version = tuple(map(int, match[1].split(".")))
            visible[match[2]].append((version, slug))

    selections = {}
    for family, candidates in visible.items():
        if not candidates:
            raise ModelPolicyError(f"no visible {FAMILIES[family]} model in native Codex catalog {catalog}")
        selections[family] = max(candidates)[1]
    return selections


def resolve_model(family: str, *, codex_home: Path | None = None) -> str:
    return resolve_models(family, codex_home=codex_home)[family]
