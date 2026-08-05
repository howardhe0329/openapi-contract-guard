"""Shared helpers and the rule->severity table (severity is for report sorting only, not gating)."""
from __future__ import annotations

from typing import Any, Optional

from model import Severity

# rule id -> severity (FR-004; sorting/summary only — no blocker/warning tiers, per clarification Q4).
SEVERITY = {
    "endpoint.removed": Severity.CRITICAL,
    "method.changed": Severity.CRITICAL,
    "request_param.required_added": Severity.HIGH,
    "request_param.required_tightened": Severity.MEDIUM,
    "request_param.type_changed": Severity.HIGH,
    "request_body.required_added": Severity.HIGH,
    "request_body.type_changed": Severity.HIGH,
    "request_body.enum_shrunk": Severity.MEDIUM,
    "request_body.media_type_changed": Severity.MEDIUM,
    "response_field.removed": Severity.HIGH,
    "response_field.type_changed": Severity.HIGH,
    "response_enum.shrunk": Severity.MEDIUM,
    "response_status.removed": Severity.CRITICAL,
}

# Out-of-scope keys ignored by the differ (FR-021): changes to these never produce risks.
OUT_OF_SCOPE_KEYS = {
    "description",
    "summary",
    "tags",
    "deprecated",
    "security",
    "servers",
    "externalDocs",
}


def normalize_schema(s: Optional[dict]) -> dict:
    """Normalize 3.0 nullable <-> 3.1 type:[..,'null'] (R4). Returns {} for non-dicts."""
    if not isinstance(s, dict):
        return {}
    s = dict(s)
    t = s.get("type")
    if isinstance(t, list):
        non_null = [x for x in t if x != "null"]
        s["type"] = non_null[0] if len(non_null) == 1 else non_null
    return s


def schema_type(s: Optional[dict]) -> Optional[Any]:
    s = normalize_schema(s)
    return s.get("type")


def schema_format(s: Optional[dict]) -> Optional[Any]:
    s = normalize_schema(s)
    return s.get("format")


def enum_set(s: Optional[dict]) -> Optional[set]:
    s = normalize_schema(s)
    e = s.get("enum")
    return set(e) if isinstance(e, list) else None


def flatten_properties(schema: Optional[dict], prefix: str = "") -> dict:
    """Return {json_pointer: subschema} for all properties, recursing into
    object.properties and array.items (covers nested response bodies like data[].status)."""
    out: dict = {}
    schema = normalize_schema(schema)
    if not isinstance(schema, dict):
        return out
    props = schema.get("properties")
    if isinstance(props, dict):
        for name, sub in props.items():
            ptr = f"{prefix}.{name}" if prefix else name
            if ptr not in out:
                out[ptr] = sub
            out.update(flatten_properties(sub, ptr))
    if schema_type(schema) == "array" and isinstance(schema.get("items"), dict):
        out.update(flatten_properties(schema["items"], (prefix + "[]") if prefix else "[]"))
    return out


def tightened_constraints(base: Optional[dict], cand: Optional[dict]) -> list:
    """Return [(constraint, before, after)] where candidate is stricter than baseline.
    Direction +1 = larger is stricter (minimum/minLength/minItems); -1 = smaller is stricter."""
    base = normalize_schema(base)
    cand = normalize_schema(cand)
    out: list = []
    for key, direction in (
        ("minimum", 1), ("minLength", 1), ("minItems", 1),
        ("maximum", -1), ("maxLength", -1), ("maxItems", -1),
    ):
        b = base.get(key)
        c = cand.get(key)
        if b is None and c is not None:
            out.append((key, None, c))  # newly added bound
        elif b is not None and c is not None:
            if (direction == 1 and c > b) or (direction == -1 and c < b):
                out.append((key, b, c))
    bp, cp = base.get("pattern"), cand.get("pattern")
    if bp is None and cp is not None:
        out.append(("pattern", None, cp))
    elif bp is not None and cp is not None and bp != cp:
        out.append(("pattern", bp, cp))  # changed pattern treated conservatively as tightening
    return out


def params_by_key(op: dict) -> dict:
    """Index an operation's parameters by (in, name)."""
    out: dict = {}
    for p in op.get("parameters") or []:
        if isinstance(p, dict):
            out[(p.get("in"), p.get("name"))] = p
    return out


def request_media_types(op: dict) -> set:
    rb = op.get("requestBody") or {}
    content = rb.get("content") if isinstance(rb, dict) else None
    return set(content.keys()) if isinstance(content, dict) else set()


def response_2xx(op: dict) -> dict:
    """Return {status: {media_type: schema_dict}} for 2xx responses (schema flattened at top)."""
    out: dict = {}
    responses = op.get("responses") or {}
    if not isinstance(responses, dict):
        return out
    for status, resp in responses.items():
        if not (isinstance(status, str) and status.startswith("2")):
            continue
        if not isinstance(resp, dict):
            continue
        content = resp.get("content") or {}
        out[status] = {mt: (body.get("schema") if isinstance(body, dict) else None)
                       for mt, body in content.items()} if isinstance(content, dict) else {}
    return out
