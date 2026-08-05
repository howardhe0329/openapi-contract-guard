"""Interface-level rules: endpoint.removed, method.changed."""
from __future__ import annotations

from model import BreakingChange, Category
from rules.shared import SEVERITY


def detect_endpoint_removed(base_ops: dict, cand_ops: dict) -> list:
    """A baseline (path, method) absent from candidate and not explained by operationId move."""
    out: list = []
    cand_opids = {op.get("operationId") for op in cand_ops.values() if op.get("operationId")}
    for (p, m), bop in base_ops.items():
        if (p, m) in cand_ops:
            continue
        opid = bop.get("operationId")
        if opid and opid in cand_opids:
            continue  # explained by method.changed
        out.append(BreakingChange(
            path=p, method=m, rule="endpoint.removed",
            category=Category.INTERFACE, severity=SEVERITY["endpoint.removed"],
            change_type="接口删除",
            reason=f"接口 {m} {p} 在候选合同中被删除，现有调用方将失效",
            recommended_action="恢复该接口，或提供替代路径与迁移指引",
            before={"operationId": opid} if opid else {"exists": True},
            after={"exists": False},
        ))
    return out


def detect_method_changed(pairs: list) -> list:
    """Same operationId present in both but under a different HTTP method."""
    out: list = []
    for pr in pairs:
        bop, cop = pr["base_op"], pr["cand_op"]
        opid = bop.get("operationId")
        if not opid:
            continue
        if pr["base_pm"][1] != pr["cand_pm"][1]:
            out.append(BreakingChange(
                path=pr["cand_pm"][0], method=pr["cand_pm"][1], rule="method.changed",
                category=Category.INTERFACE, severity=SEVERITY["method.changed"],
                change_type="HTTP 方法变更",
                reason=f"操作 {opid} 的 HTTP 方法由 {pr['base_pm'][1]} 变为 {pr['cand_pm'][1]}",
                recommended_action="保持原方法，或新增兼容方法并保留旧方法",
                before={"operationId": opid, "method": pr["base_pm"][1]},
                after={"operationId": opid, "method": pr["cand_pm"][1]},
            ))
    return out
