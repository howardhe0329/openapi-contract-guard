#!/usr/bin/env python3
"""Cloopen API Contract Guard entrypoint.

Orchestrates: config -> load -> full-surface -> diff -> allowlist -> verdict -> report -> exit.
Consumes the STRUCTURED RESULTS produced by config.py / loader.py and maps them to the report's
reason_code / verdict / exit code (the US4 consumer role). Verdict precedence:
UNVERIFIABLE (short-circuit) > FAIL (unacknowledged breaking) > PASS (none, or all acknowledged).
"""
from __future__ import annotations

import argparse
import os
import sys
from datetime import datetime, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import allowlist as allowlist_mod
import config as config_mod
import differ
import loader
import report as report_mod
from model import Unverifiable, Verdict


def run(feature_dir, config_path=None, baseline=None, candidate=None,
        allowlist=None, generated_at=None) -> dict:
    cr = config_mod.load_config(feature_dir, config_path, baseline, candidate, allowlist)
    if cr.problem:
        return _finish(cr.config or config_mod.Config(feature_dir=feature_dir),
                       Verdict.UNVERIFIABLE, [], [], Unverifiable(cr.problem, cr.details),
                       None, None, None, None, generated_at)
    cfg = cr.config

    bl = loader.load_contract(cfg.baseline_path, "baseline")
    if bl.problem:
        return _finish(cfg, Verdict.UNVERIFIABLE, [], [], Unverifiable(bl.problem, bl.details),
                       None, None, None, None, generated_at)

    cl = loader.load_contract(cfg.candidate_path, "candidate")
    if cl.problem:
        return _finish(cfg, Verdict.UNVERIFIABLE, [], [], Unverifiable(cl.problem, cl.details),
                       bl.contract, None, None, None, generated_at)

    bmaj = loader.derive_major_version(bl.contract, cfg)
    cmaj = loader.derive_major_version(cl.contract, cfg)
    if bmaj is None or cmaj is None or bmaj != cmaj:
        return _finish(cfg, Verdict.UNVERIFIABLE, [], [],
                       Unverifiable("major_version_mismatch",
                                    f"主版本不一致：baseline={bmaj} candidate={cmaj}"),
                       bl.contract, cl.contract, bmaj, cmaj, generated_at)

    ok, reason, ev = loader.check_full_surface(bl.contract, cl.contract, cfg)
    if not ok:
        return _finish(cfg, Verdict.UNVERIFIABLE, [], [],
                       Unverifiable(reason, "候选合同未确认为完整 API 表面（FR-019）", ev),
                       bl.contract, cl.contract, bmaj, cmaj, generated_at)

    risks, unclassified = differ.diff(bl.contract, cl.contract, cfg.rules)
    if unclassified:
        return _finish(cfg, Verdict.UNVERIFIABLE, [], [],
                       Unverifiable("unclassified_change",
                                    f"存在 {len(unclassified)} 处无法分类的结构变更（FR-022）",
                                    {"items": unclassified}),
                       bl.contract, cl.contract, bmaj, cmaj, generated_at)

    entries, aproblem = allowlist_mod.load_allowlist(cfg.allowlist_path, generated_at or _now())
    if aproblem:
        return _finish(cfg, Verdict.UNVERIFIABLE, [], [],
                       Unverifiable(aproblem, "allowlist 配置缺失或不可解析"),
                       bl.contract, cl.contract, bmaj, cmaj, generated_at)
    entries = allowlist_mod.apply_allowlist(risks, entries, generated_at or _now())

    verdict = Verdict.FAIL if any(not r.acknowledged for r in risks) else Verdict.PASS
    return _finish(cfg, verdict, risks, entries, None,
                   bl.contract, cl.contract, bmaj, cmaj, generated_at)


def _meta(path, contract, major) -> dict:
    m = {"path": path or ""}
    if isinstance(contract, dict):
        m["openapi_version"] = str(contract.get("openapi", ""))
    if major is not None:
        m["api_major_version"] = str(major)
    return m


def _finish(cfg, verdict, risks, exceptions, unverifiable,
            base_contract, cand_contract, bmaj, cmaj, generated_at) -> dict:
    return report_mod.build_report(
        feature=cfg.feature_dir,
        baseline_meta=_meta(cfg.baseline_path, base_contract, bmaj),
        candidate_meta=_meta(cfg.candidate_path, cand_contract, cmaj),
        verdict=verdict, risks=risks, exceptions=exceptions,
        unverifiable=unverifiable, generated_at=generated_at or _now(),
    )


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="contract_guard")
    p.add_argument("--feature", required=True)
    p.add_argument("--config")
    p.add_argument("--baseline")
    p.add_argument("--candidate")
    p.add_argument("--allowlist")
    p.add_argument("--report-dir")
    p.add_argument("--generated-at")
    a = p.parse_args(argv)
    report = run(a.feature, a.config, a.baseline, a.candidate, a.allowlist, a.generated_at)
    rdir = a.report_dir or os.path.join(a.feature, "reports")
    report_mod.write_report(report, rdir)
    print(report_mod.stdout_summary(report))
    return report["exit_code"]


if __name__ == "__main__":
    sys.exit(main())
