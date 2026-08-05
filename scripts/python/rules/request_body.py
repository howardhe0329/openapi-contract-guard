"""Request-body rules: media_type_changed, required_added, type_changed, enum_shrunk."""
from __future__ import annotations

from model import BreakingChange, Category
from rules.shared import (
    SEVERITY, enum_set, flatten_properties, request_media_types, schema_type,
)


def _body_schema(op: dict, media_type: str):
    rb = op.get("requestBody") or {}
    content = rb.get("content") if isinstance(rb, dict) else None
    if not isinstance(content, dict):
        return None
    body = content.get(media_type) or {}
    return body.get("schema") if isinstance(body, dict) else None


def _required(schema) -> set:
    if not isinstance(schema, dict):
        return set()
    req = schema.get("required")
    return set(req) if isinstance(req, list) else set()


def detect(base_op: dict, cand_op: dict, loc) -> list:
    out: list = []
    p, m = loc
    bmt = request_media_types(base_op)
    cmt = request_media_types(cand_op)

    # media_type_changed: a baseline request media type was removed.
    for mt in sorted(bmt - cmt):
        out.append(BreakingChange(
            path=p, method=m, rule="request_body.media_type_changed",
            category=Category.REQUEST, severity=SEVERITY["request_body.media_type_changed"],
            change_type="请求 media-type 变更",
            reason=f"请求体支持的 media-type {mt} 被移除，发送该格式的客户端将失败",
            recommended_action="恢复该 media-type 支持",
            before={"media_type": mt, "supported": True},
            after={"media_type": mt, "supported": False},
        ))

    # for shared media types, compare schemas.
    for mt in sorted(bmt & cmt):
        bs, cs = _body_schema(base_op, mt), _body_schema(cand_op, mt)
        bprops, cprops = flatten_properties(bs), flatten_properties(cs)
        breq, creq = _required(bs), _required(cs)

        # required_added.
        for field in sorted(creq - breq):
            out.append(BreakingChange(
                path=p, method=m, rule="request_body.required_added",
                category=Category.REQUEST, severity=SEVERITY["request_body.required_added"],
                change_type="请求体新增必填字段",
                reason=f"请求体新增必填字段 {field}（media-type {mt}）",
                recommended_action="将该字段改为可选，或提供默认值",
                before={"media_type": mt, "field": field, "required": False},
                after={"media_type": mt, "field": field, "required": True},
            ))

        # type_changed / enum_shrunk on shared fields.
        for ptr in sorted(bprops.keys() & cprops.keys()):
            if schema_type(bprops[ptr]) != schema_type(cprops[ptr]) and schema_type(bprops[ptr]) is not None:
                out.append(BreakingChange(
                    path=p, method=m, rule="request_body.type_changed",
                    category=Category.REQUEST, severity=SEVERITY["request_body.type_changed"],
                    change_type="请求体字段类型变更",
                    reason=f"请求体字段 {ptr} 类型由 {schema_type(bprops[ptr])} 变为 {schema_type(cprops[ptr])}",
                    recommended_action="保持原类型或新增兼容字段",
                    before={"media_type": mt, "field": ptr, "type": schema_type(bprops[ptr])},
                    after={"media_type": mt, "field": ptr, "type": schema_type(cprops[ptr])},
                ))
            be, ce = enum_set(bprops[ptr]), enum_set(cprops[ptr])
            if be is not None and ce is not None and (be - ce):
                out.append(BreakingChange(
                    path=p, method=m, rule="request_body.enum_shrunk",
                    category=Category.REQUEST, severity=SEVERITY["request_body.enum_shrunk"],
                    change_type="请求体枚举收缩",
                    reason=f"请求体字段 {ptr} 枚举移除了 {sorted(be - ce)}",
                    recommended_action="恢复被移除的枚举值",
                    before={"media_type": mt, "field": ptr, "enum": sorted(be)},
                    after={"media_type": mt, "field": ptr, "enum": sorted(ce)},
                ))
    return out
