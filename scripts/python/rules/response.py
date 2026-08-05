"""Response rules (2xx): response_status.removed, response_field.removed, response_field.type_changed, response_enum.shrunk."""
from __future__ import annotations

from model import BreakingChange, Category
from rules.shared import SEVERITY, enum_set, flatten_properties, response_2xx, schema_type


def detect(base_op: dict, cand_op: dict, loc) -> list:
    out: list = []
    p, m = loc
    bresp, cresp = response_2xx(base_op), response_2xx(cand_op)

    # response_status.removed.
    for status in sorted(set(bresp) - set(cresp)):
        out.append(BreakingChange(
            path=p, method=m, rule="response_status.removed",
            category=Category.RESPONSE, severity=SEVERITY["response_status.removed"],
            change_type="响应状态码删除",
            reason=f"响应状态码 {status} 被移除，依赖该状态的客户端将失效",
            recommended_action="恢复该状态码",
            before={"status": status, "exists": True},
            after={"status": status, "exists": False},
        ))

    # for shared 2xx statuses, compare schemas per media type.
    for status in sorted(set(bresp) & set(cresp)):
        for mt in sorted(set(bresp[status]) & set(cresp[status])):
            bprops = flatten_properties(bresp[status][mt])
            cprops = flatten_properties(cresp[status][mt])

            # response_field.removed (rename treated as removal of old field).
            for ptr in sorted(bprops.keys() - cprops.keys()):
                out.append(BreakingChange(
                    path=p, method=m, rule="response_field.removed",
                    category=Category.RESPONSE, severity=SEVERITY["response_field.removed"],
                    change_type="响应字段删除",
                    reason=f"响应字段 {ptr}（{status} {mt}）被移除",
                    recommended_action="恢复该字段或提供迁移指引",
                    before={"status": status, "media_type": mt, "field": ptr, "exists": True},
                    after={"status": status, "media_type": mt, "field": ptr, "exists": False},
                ))

            # type_changed / enum_shrunk on shared fields.
            for ptr in sorted(bprops.keys() & cprops.keys()):
                if schema_type(bprops[ptr]) != schema_type(cprops[ptr]) and schema_type(bprops[ptr]) is not None:
                    out.append(BreakingChange(
                        path=p, method=m, rule="response_field.type_changed",
                        category=Category.RESPONSE, severity=SEVERITY["response_field.type_changed"],
                        change_type="响应字段类型变更",
                        reason=f"响应字段 {ptr}（{status} {mt}）类型由 {schema_type(bprops[ptr])} 变为 {schema_type(cprops[ptr])}",
                        recommended_action="保持原类型或新增兼容字段",
                        before={"status": status, "media_type": mt, "field": ptr, "type": schema_type(bprops[ptr])},
                        after={"status": status, "media_type": mt, "field": ptr, "type": schema_type(cprops[ptr])},
                    ))
                be, ce = enum_set(bprops[ptr]), enum_set(cprops[ptr])
                if be is not None and ce is not None and (be - ce):
                    out.append(BreakingChange(
                        path=p, method=m, rule="response_enum.shrunk",
                        category=Category.RESPONSE, severity=SEVERITY["response_enum.shrunk"],
                        change_type="响应枚举收缩",
                        reason=f"响应字段 {ptr}（{status} {mt}）枚举移除了 {sorted(be - ce)}",
                        recommended_action="恢复被移除的枚举值",
                        before={"status": status, "media_type": mt, "field": ptr, "enum": sorted(be)},
                        after={"status": status, "media_type": mt, "field": ptr, "enum": sorted(ce)},
                    ))
    return out
