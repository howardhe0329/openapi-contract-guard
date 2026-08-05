"""Request-parameter rules: required_added, required_tightened, type_changed."""
from __future__ import annotations

from model import BreakingChange, Category
from rules.shared import (
    SEVERITY, params_by_key, schema_format, schema_type, tightened_constraints,
)


def detect(base_op: dict, cand_op: dict, loc) -> list:
    out: list = []
    p, m = loc
    bp = params_by_key(base_op)
    cp = params_by_key(cand_op)

    # required_added: a brand-new parameter that is required.
    for key, cpar in cp.items():
        if key in bp:
            continue
        if cpar.get("required") is True:
            out.append(BreakingChange(
                path=p, method=m, rule="request_param.required_added",
                category=Category.REQUEST, severity=SEVERITY["request_param.required_added"],
                change_type="新增必填参数",
                reason=f"新增必填参数 {key[0]}:{key[1]}，现有调用方未提供将失败",
                recommended_action="将该参数改为可选，或提供默认值",
                before={"exists": False},
                after={"in": key[0], "name": key[1], "required": True},
            ))

    # parameters present in both.
    for key in cp.keys() & bp.keys():
        bpar, cpar = bp[key], cp[key]
        breq = bpar.get("required", False) is True
        creq = cpar.get("required", False) is True

        # required_tightened: optional -> required.
        if not breq and creq:
            out.append(BreakingChange(
                path=p, method=m, rule="request_param.required_tightened",
                category=Category.REQUEST, severity=SEVERITY["request_param.required_tightened"],
                change_type="可选参数改为必填",
                reason=f"参数 {key[0]}:{key[1]} 由可选改为必填",
                recommended_action="恢复为可选，或提供默认值",
                before={"in": key[0], "name": key[1], "required": False},
                after={"in": key[0], "name": key[1], "required": True},
            ))

        # required_tightened: constraint tightened (always checked).
        for cname, b, c in tightened_constraints(bpar.get("schema"), cpar.get("schema")):
            out.append(BreakingChange(
                path=p, method=m, rule="request_param.required_tightened",
                category=Category.REQUEST, severity=SEVERITY["request_param.required_tightened"],
                change_type="参数约束收紧",
                reason=f"参数 {key[0]}:{key[1]} 的 {cname} 收紧",
                recommended_action="放宽约束以兼容现有调用",
                before={"in": key[0], "name": key[1], "constraint": cname, "value": b},
                after={"in": key[0], "name": key[1], "constraint": cname, "value": c},
            ))

        # type_changed.
        bt = (schema_type(bpar.get("schema")), schema_format(bpar.get("schema")))
        ct = (schema_type(cpar.get("schema")), schema_format(cpar.get("schema")))
        if bt != (None, None) and ct != (None, None) and bt != ct:
            out.append(BreakingChange(
                path=p, method=m, rule="request_param.type_changed",
                category=Category.REQUEST, severity=SEVERITY["request_param.type_changed"],
                change_type="参数类型变更",
                reason=f"参数 {key[0]}:{key[1]} 类型由 {_fmt(bt)} 变为 {_fmt(ct)}",
                recommended_action="保持原类型或新增兼容字段",
                before={"in": key[0], "name": key[1], "type": bt[0], "format": bt[1]},
                after={"in": key[0], "name": key[1], "type": ct[0], "format": ct[1]},
            ))
    return out


def _fmt(t):
    return f"{t[0] or ''}/{t[1] or ''}".strip("/")
