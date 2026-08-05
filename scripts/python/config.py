"""Configuration loading + candidate unique-location resolution (FR-002/020).

Produces STRUCTURED RESULTS only (the determination). It does NOT map results to report
reason_codes / verdict / exit — that orchestration lives in contract_guard (the US4 consumer).
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field

import yaml

DEFAULT_CONFIG_REL = ".specify/extensions/contract-guard/contract-guard-config.yml"

DEFAULT_RULES = {
    "endpoint.removed": True, "method.changed": True,
    "request_param.required_added": True, "request_param.required_tightened": True,
    "request_param.type_changed": True,
    "request_body.required_added": True, "request_body.type_changed": True,
    "request_body.enum_shrunk": True, "request_body.media_type_changed": True,
    "response_field.removed": True, "response_field.type_changed": True,
    "response_enum.shrunk": True, "response_status.removed": True,
}


@dataclass
class Config:
    feature_dir: str
    baseline_path: str = ""
    candidate_path: str = ""
    allowlist_path: str = ""
    candidate_scope: str = "full"
    rules: dict = field(default_factory=lambda: dict(DEFAULT_RULES))
    api_major_version_source: str = "info_version"
    api_major_version: str = ""
    block_on_fail: bool = False
    report_dir: str = ""


@dataclass
class ConfigResult:
    config: Config = None
    problem: str = None  # config_missing | candidate_ambiguous | candidate_out_of_bounds | None
    details: str = ""


def _has_glob(p: str) -> bool:
    return any(c in p for c in "*?[")


def _resolve_within(path: str, feature_dir: str) -> str:
    if os.path.isabs(path):
        return os.path.abspath(path)
    for base in (feature_dir, os.getcwd()):
        cand = os.path.abspath(os.path.join(base, path))
        if os.path.exists(cand):
            return cand
    return os.path.abspath(os.path.join(feature_dir, path))


def load_config(feature_dir, config_path=None, baseline=None, candidate=None, allowlist=None) -> ConfigResult:
    feature_dir = os.path.abspath(feature_dir or ".")
    cpath = config_path or os.environ.get("CONTRACT_GUARD_CONFIG") or _resolve_within(DEFAULT_CONFIG_REL, feature_dir)

    data = None
    if cpath and os.path.isfile(cpath):
        try:
            with open(cpath, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f) or {}
        except Exception as e:
            return ConfigResult(problem="config_missing", details=f"配置不可解析：{e}")
        if not isinstance(data, dict):
            return ConfigResult(problem="config_missing", details="配置根不是映射")
    elif baseline and candidate:
        # No config file, but both contracts provided on the CLI -> proceed with defaults.
        data = {"baseline_path": baseline, "candidate_path": candidate, "allowlist_path": allowlist or ""}
    else:
        return ConfigResult(problem="config_missing", details=f"配置文件未找到：{cpath}")

    cfg = Config(feature_dir=feature_dir)
    cfg.baseline_path = baseline or data.get("baseline_path", "") or ""
    cfg.candidate_path = candidate or data.get("candidate_path", "") or ""
    cfg.allowlist_path = allowlist or data.get("allowlist_path", "") or ""
    cfg.candidate_scope = data.get("candidate_scope", "full") or "full"
    rules = dict(DEFAULT_RULES)
    rules.update({k: bool(v) for k, v in (data.get("rules") or {}).items()})
    cfg.rules = rules
    cfg.api_major_version_source = data.get("api_major_version_source", "info_version")
    cfg.api_major_version = data.get("api_major_version", "") or ""
    cfg.block_on_fail = bool(data.get("block_on_fail", False))
    cfg.report_dir = data.get("report_dir", "") or ""

    # candidate unique-location + bounds (FR-020). Existence is loader's job (candidate_missing).
    if cfg.candidate_path:
        if _has_glob(cfg.candidate_path):
            return ConfigResult(config=cfg, problem="candidate_ambiguous",
                                details=f"候选路径含通配符：{cfg.candidate_path}")
        if os.path.isabs(cfg.candidate_path):
            cand_abs = os.path.abspath(cfg.candidate_path)
        else:
            cand_abs = os.path.abspath(os.path.join(feature_dir, cfg.candidate_path))
        if not (cand_abs == feature_dir or cand_abs.startswith(feature_dir + os.sep)):
            return ConfigResult(config=cfg, problem="candidate_out_of_bounds",
                                details=f"候选路径逃逸功能目录：{cfg.candidate_path}")
        cfg.candidate_path = cand_abs

    if cfg.baseline_path:
        cfg.baseline_path = _resolve_within(cfg.baseline_path, feature_dir)
    if cfg.allowlist_path:
        cfg.allowlist_path = _resolve_within(cfg.allowlist_path, feature_dir)

    return ConfigResult(config=cfg, problem=None)
