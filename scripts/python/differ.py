"""Differ: pairs baseline/candidate operations, runs the 13 rules, and detects unclassified changes.

Out-of-scope changes (description/tags/servers/deprecated/security/x-*/callbacks) are never
inspected, so they never produce risks (FR-021). In-scope structural changes that none of the
13 rules classifies and that cannot be confirmed non-breaking become unclassified_change (FR-022).
"""
from __future__ import annotations

from typing import Any, Optional

from rules import endpoints, request_body, request_params, response
from rules.shared import flatten_properties, response_2xx, schema_type

HTTP_METHODS = ("get", "post", "put", "delete", "patch", "head", "options", "trace")


def index_operations(contract: Optional[dict]) -> dict:
    """Return {(path, METHOD): operation_dict}."""
    out: dict = {}
    paths = (contract or {}).get("paths") or {}
    if not isinstance(paths, dict):
        return out
    for path, item in paths.items():
        if not isinstance(item, dict):
            continue
        for method in HTTP_METHODS:
            if method in item:
                out[(path, method.upper())] = item[method] or {}
    return out


def pair_operations(base_ops: dict, cand_ops: dict):
    """Match operations by operationId (stable identity), falling back to (path, method)."""
    pairs: list = []
    cand_by_id: dict = {}
    used_cand: set = set()
    for cpm, cop in cand_ops.items():
        oid = cop.get("operationId") if isinstance(cop, dict) else None
        if oid:
            cand_by_id.setdefault(oid, []).append(cpm)

    for bpm, bop in base_ops.items():
        oid = bop.get("operationId") if isinstance(bop, dict) else None
        matched = None
        if oid and oid in cand_by_id:
            for cpm in cand_by_id[oid]:
                if cpm not in used_cand:
                    matched = cpm
                    break
        if matched is None and bpm in cand_ops and bpm not in used_cand:
            matched = bpm
        if matched is None:
            continue  # baseline op absent in candidate -> handled by endpoint.removed
        used_cand.add(matched)
        pairs.append({"base_pm": bpm, "base_op": bop,
                      "cand_pm": matched, "cand_op": cand_ops[matched]})
    return pairs


def diff(base: dict, cand: dict, rules: dict):
    """Return (risks: list[BreakingChange], unclassified: list[evidence] or None)."""
    base_ops = index_operations(base)
    cand_ops = index_operations(cand)
    pairs = pair_operations(base_ops, cand_ops)

    risks: list = []
    risks += endpoints.detect_endpoint_removed(base_ops, cand_ops)
    risks += endpoints.detect_method_changed(pairs)
    for pr in pairs:
        loc = pr["cand_pm"]
        risks += request_params.detect(pr["base_op"], pr["cand_op"], loc)
        risks += request_body.detect(pr["base_op"], pr["cand_op"], loc)
        risks += response.detect(pr["base_op"], pr["cand_op"], loc)

    # apply rule toggles (default all on)
    risks = [r for r in risks if rules.get(r.rule, True)]

    unclassified = detect_unclassified(pairs)
    return risks, unclassified


# --- unclassified detection (FR-022) ----------------------------------------

def _op_schemas(base_op: dict, cand_op: dict):
    """Yield (label, base_schema, cand_schema) for request body + 2xx response schemas."""
    brb = base_op.get("requestBody") or {}
    crb = cand_op.get("requestBody") or {}
    bcontent = brb.get("content") if isinstance(brb, dict) else None
    ccontent = crb.get("content") if isinstance(crb, dict) else None
    if isinstance(bcontent, dict) and isinstance(ccontent, dict):
        for mt in sorted(set(bcontent) & set(ccontent)):
            bs = (bcontent.get(mt) or {}).get("schema")
            cs = (ccontent.get(mt) or {}).get("schema")
            yield f"requestBody.{mt}", bs, cs
    br = response_2xx(base_op)
    cr = response_2xx(cand_op)
    for status in sorted(set(br) & set(cr)):
        for mt in sorted(set(br[status]) & set(cr[status])):
            yield f"response.{status}.{mt}", br[status][mt], cr[status][mt]


def _ap_restricted(b: dict, c: dict) -> bool:
    bap = b.get("additionalProperties") if isinstance(b, dict) else None
    cap = c.get("additionalProperties") if isinstance(c, dict) else None
    # baseline allowed (None or True) -> candidate False is a restriction
    return bap in (None, True) and cap is False


def _ev(loc, label, ptr, note, before, after) -> dict:
    return {
        "location": f"{loc[1]} {loc[0]}",
        "pointer": f"{label}.{ptr}",
        "classification_attempt": note,
        "before": _min(before),
        "after": _min(after),
    }


def _min(v) -> Any:
    """Strip example/examples/PII-like keys; keep only structural keywords."""
    if isinstance(v, dict):
        return {k: _min(val) for k, val in v.items()
                if k in ("type", "format", "enum", "required", "additionalProperties",
                         "oneOf", "anyOf", "allOf", "discriminator", "properties")}
    return v


def detect_unclassified(pairs: list):
    evidence: list = []
    for pr in pairs:
        loc = pr["cand_pm"]
        for label, bs, cs in _op_schemas(pr["base_op"], pr["cand_op"]):
            bprops = flatten_properties(bs)
            cprops = flatten_properties(cs)
            for ptr in sorted(set(bprops) | set(cprops)):
                bsub = bprops.get(ptr, {}) or {}
                csub = cprops.get(ptr, {}) or {}
                if _ap_restricted(bsub, csub):
                    evidence.append(_ev(loc, label, ptr, "additionalProperties restricted",
                                        bsub.get("additionalProperties"), csub.get("additionalProperties")))
                for kw in ("oneOf", "anyOf", "allOf"):
                    if (kw in bsub or kw in csub) and bsub.get(kw) != csub.get(kw):
                        evidence.append(_ev(loc, label, ptr, f"{kw} composition changed",
                                            bsub.get(kw), csub.get(kw)))
                if bsub.get("discriminator") != csub.get("discriminator") and (
                        bsub.get("discriminator") is not None or csub.get("discriminator") is not None):
                    evidence.append(_ev(loc, label, ptr, "discriminator changed",
                                        bsub.get("discriminator"), csub.get("discriminator")))
                if (schema_type(bsub) == schema_type(csub)
                        and bsub.get("format") != csub.get("format")
                        and (bsub.get("format") or csub.get("format"))):
                    evidence.append(_ev(loc, label, ptr, "format changed",
                                        bsub.get("format"), csub.get("format")))
    return evidence or None
