#!/usr/bin/env python3
"""Validate registry/host-invoke-methods.json against its closed schema and cross-entry invariants."""

from __future__ import annotations

import datetime
import json
import re
import sys
from pathlib import Path

REGISTRY_DIR = Path(__file__).resolve().parent
REPO_ROOT = REGISTRY_DIR.parent
SCHEMA_PATH = REGISTRY_DIR / "host-invoke-methods.schema.json"
DATA_PATH = REGISTRY_DIR / "host-invoke-methods.json"


def json_type_ok(value, expected: str) -> bool:
    if expected == "object":
        return isinstance(value, dict)
    if expected == "array":
        return isinstance(value, list)
    if expected == "string":
        return isinstance(value, str)
    if expected == "boolean":
        return isinstance(value, bool)
    if expected == "integer":
        return type(value) is int
    if expected == "number":
        return type(value) in (int, float)
    raise ValueError(f"unsupported schema type: {expected}")


def resolve_ref(root, ref: str):
    if not ref.startswith("#/"):
        raise ValueError(f"unsupported $ref: {ref}")
    node = root
    for part in ref[2:].split("/"):
        node = node[part]
    return node


def validate_node(value, schema, root, path: str, errors: list[str]) -> None:
    if "$ref" in schema:
        validate_node(value, resolve_ref(root, schema["$ref"]), root, path, errors)
    if "allOf" in schema:
        for sub in schema["allOf"]:
            validate_node(value, sub, root, path, errors)
    if "type" in schema and not json_type_ok(value, schema["type"]):
        errors.append(f"{path}: expected {schema['type']}, got {type(value).__name__}")
        return
    if "const" in schema and value != schema["const"]:
        errors.append(f"{path}: expected const {schema['const']!r}, got {value!r}")
    if "enum" in schema and value not in schema["enum"]:
        errors.append(f"{path}: expected one of {schema['enum']!r}, got {value!r}")
    if isinstance(value, str):
        if "minLength" in schema and len(value) < schema["minLength"]:
            errors.append(f"{path}: shorter than minLength {schema['minLength']}")
        if "maxLength" in schema and len(value) > schema["maxLength"]:
            errors.append(f"{path}: longer than maxLength {schema['maxLength']}")
        if "pattern" in schema and not re.search(schema["pattern"], value):
            errors.append(f"{path}: does not match pattern {schema['pattern']!r}")
        if schema.get("format") == "date":
            try:
                datetime.date.fromisoformat(value)
            except ValueError:
                errors.append(f"{path}: not a valid ISO 8601 calendar date YYYY-MM-DD")
    if type(value) is int and "minimum" in schema and value < schema["minimum"]:
        errors.append(f"{path}: below minimum {schema['minimum']}")
    if isinstance(value, list):
        if "minItems" in schema and len(value) < schema["minItems"]:
            errors.append(f"{path}: fewer than minItems {schema['minItems']}")
        if "items" in schema:
            for idx, item in enumerate(value):
                validate_node(item, schema["items"], root, f"{path}[{idx}]", errors)
    if isinstance(value, dict):
        if "minProperties" in schema and len(value) < schema["minProperties"]:
            errors.append(f"{path}: fewer than minProperties {schema['minProperties']}")
        for req in schema.get("required", []):
            if req not in value:
                errors.append(f"{path}: missing required property {req!r}")
        props = schema.get("properties", {})
        patterns = schema.get("patternProperties", {})
        if "propertyNames" in schema:
            for key in value:
                validate_node(key, schema["propertyNames"], root, f"{path}.<key:{key}>", errors)
        matched = set()
        for key, sub in props.items():
            if key in value:
                matched.add(key)
                validate_node(value[key], sub, root, f"{path}.{key}", errors)
        for pattern, sub in patterns.items():
            for key, item in value.items():
                if re.search(pattern, key):
                    matched.add(key)
                    validate_node(item, sub, root, f"{path}.{key}", errors)
        extra = [k for k in value if k not in matched]
        if extra:
            addl = schema.get("additionalProperties", True)
            if addl is False:
                for key in extra:
                    errors.append(f"{path}: unexpected property {key!r}")
            elif isinstance(addl, dict):
                for key in extra:
                    validate_node(value[key], addl, root, f"{path}.{key}", errors)


def cross_checks(data, errors: list[str]) -> None:
    methods = data.get("methods", [])
    snapshot = data.get("read_only_counterparts_snapshot", [])
    if data.get("entries_count") != len(methods):
        errors.append(
            f"entries_count={data.get('entries_count')} does not match len(methods)={len(methods)}"
        )

    def pairs(entries):
        return [(e["service"], e["method"]) for e in entries]

    method_pairs = pairs(methods)
    if len(set(method_pairs)) != len(method_pairs):
        errors.append("methods contains duplicate (service, method) pairs")
    snap_pairs = pairs(snapshot)
    if len(set(snap_pairs)) != len(snap_pairs):
        errors.append("read_only_counterparts_snapshot contains duplicate pairs")
    if set(method_pairs) & set(snap_pairs):
        errors.append("methods and read_only_counterparts_snapshot overlap")

    ann_keys = set(data.get("annotations", {}).keys())
    expected_ann = {f"{s}.{m}" for s, m in method_pairs}
    if ann_keys != expected_ann:
        errors.append(
            f"annotations keys mismatch: missing={sorted(expected_ann - ann_keys)} extra={sorted(ann_keys - expected_ann)}"
        )

    cap_methods = {}
    for cap in data.get("capabilities", []):
        cap_methods.setdefault(cap["name"], set()).update(cap["methods"])
    for entry in methods:
        key = f"{entry['service']}.{entry['method']}"
        if key not in cap_methods.get(entry["capability"], set()):
            errors.append(f"{key}: capability {entry['capability']} does not list method {key}")
    all_cap_declared = set().union(*cap_methods.values()) if cap_methods else set()
    if all_cap_declared != expected_ann:
        errors.append(
            "capabilities[].methods must cover exactly the mutation candidates; "
            f"declared_only={sorted(all_cap_declared - expected_ann)} missing={sorted(expected_ann - all_cap_declared)}"
        )

    pre_ids = [p["id"] for p in data.get("preconditions", [])]
    if len(set(pre_ids)) != len(pre_ids):
        errors.append("preconditions contains duplicate ids")
    if not {"P1", "P2", "P3", "P4", "P5", "P6"}.issubset(set(pre_ids)):
        errors.append("preconditions must include P1-P6")

    idem = data.get("idempotency_policy", {}).get("applies_to", [])
    expected_idem = [
        f"{e['service']}.{e['method']}" for e in methods if e["capability"] == "secrets.own"
    ]
    if sorted(idem) != sorted(expected_idem):
        errors.append(f"idempotency_policy.applies_to={idem} does not match secrets entries")

    handoff = data.get("handoff_contract", {})
    for field in ("canonical_path", "human_doc", "schema_path", "validator_path"):
        rel = handoff.get(field)
        if rel and not (REPO_ROOT / rel).is_file():
            errors.append(f"handoff_contract.{field} points to missing file {rel}")


def main() -> int:
    try:
        schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
        data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"FAIL: cannot load registry or schema: {exc}", file=sys.stderr)
        return 1

    errors: list[str] = []
    validate_node(data, schema, schema, "$", errors)
    cross_checks(data, errors)
    if errors:
        print(f"FAIL: {len(errors)} validation error(s)", file=sys.stderr)
        for err in errors:
            print(f"  - {err}", file=sys.stderr)
        return 1
    print(
        f"OK: format_version={data['format_version']} entries={len(data['methods'])} "
        f"preconditions={len(data['preconditions'])} schema={SCHEMA_PATH.name}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
