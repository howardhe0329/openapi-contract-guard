"""Report building (FR-006/008/012/016/017): structured JSON + human-readable Markdown.

Content is minimized: only locating/judging info; no examples, PII, internal hostnames, or secrets.
"""
from __future__ import annotations

import json
import os

from model import VERDICT_EXIT


def build_report(*, feature, baseline_meta, candidate_meta, verdict, risks,
                 exceptions, unverifiable, generated_at) -> dict:
    by_sev = {"critical": 0, "high": 0, "medium": 0}
    ack = 0
    for r in risks:
        by_sev[r.severity.value] = by_sev.get(r.severity.value, 0) + 1
        if r.acknowledged:
            ack += 1
    return {
        "schema_version": "1.0",
        "tool": "cloopen-api-contract-guard",
        "generated_at": generated_at,
        "feature": feature,
        "baseline": baseline_meta,
        "candidate": candidate_meta,
        "verdict": verdict.value,
        "exit_code": VERDICT_EXIT[verdict],
        "summary": {
            "total": len(risks),
            "by_severity": by_sev,
            "acknowledged": ack,
            "unclassified": 1 if (unverifiable and unverifiable.reason_code == "unclassified_change") else 0,
        },
        "risks": [r.to_dict() for r in risks],
        "exceptions": [e.to_dict() for e in exceptions],
        "unverifiable": unverifiable.to_dict() if unverifiable else None,
    }


def write_report(report: dict, report_dir: str):
    os.makedirs(report_dir, exist_ok=True)
    jpath = os.path.join(report_dir, "contract-guard-report.json")
    mpath = os.path.join(report_dir, "contract-guard-report.md")
    with open(jpath, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    with open(mpath, "w", encoding="utf-8") as f:
        f.write(_markdown(report))
    return jpath, mpath


def _markdown(r: dict) -> str:
    lines = ["# API Contract Guard 报告", ""]
    lines.append(f"结论：**{r['verdict']}**（exit {r['exit_code']}）")
    s = r["summary"]
    lines.append(f"汇总：{s['total']} 项风险（critical {s['by_severity']['critical']} / "
                 f"high {s['by_severity']['high']} / medium {s['by_severity']['medium']}），"
                 f"例外 {s['acknowledged']}")
    if r["risks"]:
        lines.append("")
        lines.append("| 路径 | 方法 | 规则 | 变更类型 | 严重度 | 前 → 后 | 建议动作 |")
        lines.append("|---|---|---|---|---|---|---|")
        for rk in r["risks"]:
            lines.append(f"| {rk['path']} | {rk['method']} | {rk['rule']} | {rk['change_type']} | "
                         f"{rk['severity']} | {_mini(rk['before'])} → {_mini(rk['after'])} | "
                         f"{rk['recommended_action']} |")
    if r["exceptions"]:
        lines += ["", "## 已确认接受的例外"]
        for e in r["exceptions"]:
            lines.append(f"- {e['id']} ({e['state']}): risk `{e['risk_id']}` — {e['reason']}")
    if r["unverifiable"]:
        u = r["unverifiable"]
        lines += ["", f"## 无法验证：`{u['reason_code']}` — {u['details']}"]
    return "\n".join(lines) + "\n"


def _mini(d) -> str:
    if isinstance(d, dict):
        return ", ".join(f"{k}={v}" for k, v in list(d.items())[:4])
    return str(d)


def stdout_summary(report: dict) -> str:
    if report["unverifiable"]:
        u = report["unverifiable"]
        return f"[contract-guard] {report['verdict']} (exit {report['exit_code']}): " \
               f"{u['reason_code']} — {u['details']}"
    s = report["summary"]
    return f"[contract-guard] {report['verdict']} (exit {report['exit_code']}): " \
           f"{s['total']} risks, {s['acknowledged']} acknowledged"
