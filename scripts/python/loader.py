"""OpenAPI loader: locate + parse + validate a single self-contained 3.0/3.1 doc (FR-002/018),
major-version derivation (FR-015/R5), and the full-surface precondition (FR-019/SC-014/T047).

Produces STRUCTURED RESULTS only. Does NOT map to report reason_codes / verdict / exit.
"""
from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Optional

import yaml


@dataclass
class LoadResult:
    contract: Optional[dict] = None
    problem: Optional[str] = None  # baseline_missing | candidate_missing | unparseable | unsupported_form
    details: str = ""


def load_contract(path: str, role: str) -> LoadResult:
    if not path or not os.path.isfile(path):
        return LoadResult(problem=f"{role}_missing", details=f"{role} 合同缺失或不可读：{path}")
    try:
        with open(path, "r", encoding="utf-8") as f:
            raw = f.read()
    except Exception as e:
        return LoadResult(problem=f"{role}_missing", details=f"{role} 合同不可读：{e}")

    try:
        if path.lower().endswith(".json"):
            data = json.loads(raw)
        else:
            try:
                data = yaml.safe_load(raw)
            except Exception:
                data = json.loads(raw)
    except Exception as e:
        return LoadResult(problem="unparseable", details=f"{role} 合同不可解析：{e}")

    if not isinstance(data, dict):
        return LoadResult(problem="unparseable", details=f"{role} 合同根不是对象")

    if "openapi" not in data:
        return LoadResult(problem="unparseable", details=f"{role} 非 OpenAPI 文档（缺少 openapi 字段）")
    ov = str(data.get("openapi", ""))
    if not (ov.startswith("3.0") or ov.startswith("3.1")):
        return LoadResult(problem="unparseable", details=f"{role} 仅支持 OpenAPI 3.0/3.1，实际为 {ov}")

    ext = _find_external_ref(data)
    if ext:
        return LoadResult(problem="unsupported_form",
                          details=f"{role} 含外部/远程 $ref（不支持多文件）：{ext}")
    return LoadResult(contract=data)


def _find_external_ref(node, path=""):
    if isinstance(node, dict):
        for k, v in node.items():
            if k == "$ref" and isinstance(v, str) and not v.startswith("#"):
                return v
            r = _find_external_ref(v, f"{path}.{k}")
            if r:
                return r
    elif isinstance(node, list):
        for i, v in enumerate(node):
            r = _find_external_ref(v, f"{path}[{i}]")
            if r:
                return r
    return None


def derive_major_version(contract: dict, cfg) -> Optional[str]:
    if getattr(cfg, "api_major_version", ""):
        return str(cfg.api_major_version)
    src = getattr(cfg, "api_major_version_source", "info_version") or "info_version"
    if src == "server_prefix":
        for s in (contract.get("servers") or []):
            url = (s or {}).get("url", "") if isinstance(s, dict) else ""
            m = re.search(r"/v(\d+)(/|$|\?)", url)
            if m:
                return m.group(1)
        return None
    # info_version (default)
    ver = str((contract.get("info") or {}).get("version", ""))
    if not ver:
        return None
    m = re.match(r"\s*v?(\d+)", ver)
    return m.group(1) if m else None


def check_full_surface(base: dict, cand: dict, cfg):
    """FR-019/SC-014 precondition. Returns (ok, reason_code, evidence). Not an accepted assumption."""
    if (getattr(cfg, "candidate_scope", "full") or "full") != "full":
        return False, "candidate_not_full_surface", {"declared_scope": cfg.candidate_scope}
    bpaths = set(((base or {}).get("paths") or {}).keys())
    cpaths = set(((cand or {}).get("paths") or {}).keys())
    if bpaths and cpaths and not (bpaths & cpaths):
        return False, "candidate_not_full_surface", {
            "baseline_paths": sorted(bpaths), "candidate_paths": sorted(cpaths), "common": 0}
    return True, None, None
