"""Versioned data contracts (JSON Schema, draft 2020-12). Every contract carries brandId + workspaceId.

    validate(obj)                 → raises ContractError naming the field
    assert_same_scope(a, b, ...)  → refuses mixing brands/workspaces in one job
"""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import jsonschema

DIR = Path(__file__).with_name("contracts")
NAMES = ("BrandProfile", "ContentBrief", "EvidenceRecord", "Asset", "RenderJob", "ExportManifest")


class ContractError(ValueError):
    pass


@lru_cache(maxsize=None)
def schema(name: str) -> dict:
    return json.loads((DIR / f"{name}.schema.json").read_text("utf-8"))


def validate(obj: dict) -> str:
    tag = obj.get("schema", "")
    name, _, ver = tag.partition("/")
    if name not in NAMES or ver != "v1":
        raise ContractError(f"unknown contract {tag!r}")
    try:
        jsonschema.Draft202012Validator(schema(name)).validate(obj)
    except jsonschema.ValidationError as e:
        where = "/".join(str(x) for x in e.absolute_path) or "(root)"
        raise ContractError(f"{tag}: {where}: {e.message}") from None
    return name


def assert_same_scope(*objs: dict) -> tuple[str, str]:
    scopes = {(o["brandId"], o["workspaceId"]) for o in objs}
    if len(scopes) != 1:
        raise ContractError(f"objects from different brands/workspaces cannot be combined: {sorted(scopes)}")
    return scopes.pop()
