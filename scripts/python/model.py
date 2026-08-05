"""Data model for Cloopen API Contract Guard (language-agnostic structures as Python dataclasses)."""
from __future__ import annotations

import hashlib
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any, Optional


class Severity(str, Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"


class Category(str, Enum):
    INTERFACE = "interface"
    REQUEST = "request"
    RESPONSE = "response"


class Verdict(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    UNVERIFIABLE = "UNVERIFIABLE"


class ExceptionState(str, Enum):
    ACTIVE = "active"
    EXPIRED = "expired"
    STALE = "stale"


VERDICT_EXIT = {Verdict.PASS: 0, Verdict.FAIL: 1, Verdict.UNVERIFIABLE: 2}

# Canonical, ordered set of UNVERIFIABLE reason codes.
# NOTE: 9 input-level codes + `candidate_not_full_surface` (added per FR-019/SC-014/T047
# full-surface precondition). See completion report for the spec(9) <-> tasks(T047) reconciliation.
REASON_CODES = (
    "config_missing",
    "baseline_missing",
    "candidate_missing",
    "candidate_ambiguous",
    "candidate_out_of_bounds",
    "candidate_not_full_surface",
    "unparseable",
    "unsupported_form",
    "major_version_mismatch",
    "unclassified_change",
)


def risk_id(path: str, method: str, rule: str) -> str:
    """Stable 8-char id = sha1(path|method|rule)[:8]. Deterministic (no randomness)."""
    h = hashlib.sha1(f"{path}|{method}|{rule}".encode("utf-8")).hexdigest()
    return h[:8]


@dataclass
class BreakingChange:
    path: str
    method: str
    rule: str
    category: Category
    severity: Severity
    change_type: str
    reason: str
    recommended_action: str
    before: dict = field(default_factory=dict)
    after: dict = field(default_factory=dict)
    acknowledged: bool = False

    @property
    def id(self) -> str:
        return risk_id(self.path, self.method, self.rule)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["id"] = self.id
        d["category"] = self.category.value
        d["severity"] = self.severity.value
        # order keys for stable output
        return {
            "id": d["id"],
            "path": d["path"],
            "method": d["method"],
            "rule": d["rule"],
            "category": d["category"],
            "severity": d["severity"],
            "change_type": d["change_type"],
            "before": d["before"],
            "after": d["after"],
            "reason": d["reason"],
            "recommended_action": d["recommended_action"],
            "acknowledged": d["acknowledged"],
        }


@dataclass
class ExceptionEntry:
    id: str
    risk_id: str
    reason: str
    expires: Optional[str] = None
    state: ExceptionState = ExceptionState.ACTIVE

    def to_dict(self) -> dict:
        d = asdict(self)
        d["state"] = self.state.value
        return d


@dataclass
class Unverifiable:
    reason_code: str
    details: str
    evidence: Optional[dict] = None

    def to_dict(self) -> dict:
        d: dict = {"reason_code": self.reason_code, "details": self.details}
        if self.evidence:
            d["evidence"] = self.evidence
        return d
