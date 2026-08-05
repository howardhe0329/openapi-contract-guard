"""Allowlist application (FR-013): pure-data declarations only (no executable logic).

Full-coverage downgrade (FAIL -> PASS), expired reverts a risk to unacknowledged,
stale (unmatched) exceptions are visible but do not affect the verdict.
"""
from __future__ import annotations

import os
from datetime import datetime
from typing import Optional, Tuple

import yaml

from model import ExceptionEntry, ExceptionState


def load_allowlist(path: str, today: str) -> Tuple[list, Optional[str]]:
    """Return (entries, problem). problem='config_missing' if configured path absent/unreadable."""
    if not path:
        return [], None
    if not os.path.isfile(path):
        return [], "config_missing"
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = yaml.safe_load(f) or {}
    except Exception:
        return [], "config_missing"
    entries: list = []
    for e in (data.get("exceptions") if isinstance(data, dict) else None) or []:
        if not isinstance(e, dict):
            continue
        entries.append(ExceptionEntry(
            id=str(e.get("id", "")),
            risk_id=str(e.get("risk_id", "")),
            reason=str(e.get("reason", "")),
            expires=str(e["expires"]) if e.get("expires") else None,
        ))
    return entries, None


def apply_allowlist(risks: list, entries: list, today: str) -> list:
    """Mark matched ACTIVE risks acknowledged; compute exception states. Returns entries."""
    risk_by_id = {r.id: r for r in risks}
    today_d = _parse_date(today)
    for e in entries:
        if e.risk_id in risk_by_id:
            if e.expires and today_d and _parse_date(e.expires) < today_d:
                e.state = ExceptionState.EXPIRED  # risk stays unacknowledged -> may keep FAIL
            else:
                e.state = ExceptionState.ACTIVE
                risk_by_id[e.risk_id].acknowledged = True
        else:
            e.state = ExceptionState.STALE
    return entries


def _parse_date(s: str):
    try:
        return datetime.strptime(str(s)[:10], "%Y-%m-%d").date()
    except Exception:
        return None
