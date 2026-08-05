# Cloopen API Contract Guard

**English** | [简体中文](./README.zh-CN.md)

A Spec Kit extension that compares a **baseline OpenAPI contract** (the currently published API snapshot) against a feature's **candidate OpenAPI contract** at the `after_plan` stage, and reports breaking changes that could harm existing callers.

- **Three-state verdict**: `PASS` / `FAIL` / `UNVERIFIABLE` → exit codes `0` / `1` / `2`.
- **Advisory by default** (`optional: true` hook — does not block `/plan → /tasks`).
- **Offline & read-only**: no network egress, no secrets, no mutation of contract/source files.
- **Traceable**: every risk carries path, method, rule id, before→after values, severity, and a recommended action.

## Verdict semantics

| Exit | Verdict | Meaning |
|------|---------|---------|
| `0` | `PASS` | No breaking changes, or all breaking changes acknowledged via allowlist |
| `1` | `FAIL` | Unacknowledged breaking changes present |
| `2` | `UNVERIFIABLE` | Missing / unparseable / unsupported form / candidate non-unique or out-of-bounds / major-version mismatch / unclassifiable change — **never reports PASS** |

## Breaking-change rules (13)

Interface: `endpoint.removed`, `method.changed`
Request params: `request_param.required_added`, `request_param.required_tightened`, `request_param.type_changed`
Request body: `request_body.required_added`, `request_body.type_changed`, `request_body.enum_shrunk`, `request_body.media_type_changed`
Response: `response_field.removed`, `response_field.type_changed`, `response_enum.shrunk`, `response_status.removed`

Non-breaking additions (new endpoints/optional params/enum values/2xx fields/status codes, relaxed constraints, removing a required request field) are **not** reported.

## Commands

| Command | Description |
|---------|-------------|
| `speckit.contract-guard.check` | Run the contract compatibility check and emit the report |

## Hooks

| Event | Command | Optional | Description |
|-------|---------|----------|-------------|
| `after_plan` | `speckit.contract-guard.check` | Yes | Compare baseline vs candidate; advisory (non-blocking by design, pending R3 validation) |

## Configuration

Stored in `.specify/extensions/contract-guard/contract-guard-config.yml` (copied from `config-template.yml`):

```yaml
baseline_path: "samples/baseline.openapi.yaml"
candidate_path: "contracts/candidate.openapi.json"  # feature-dir single file; no glob
allowlist_path: ""
candidate_scope: "full"
rules: { endpoint.removed: true, ... }   # 13 toggles, default all on
api_major_version_source: "info_version"  # explicit | info_version | server_prefix
block_on_fail: false                      # advisory default
```

The candidate path MUST resolve to exactly one feature-directory-relative file. Ambiguous → `candidate_ambiguous`; escaping the feature dir → `candidate_out_of_bounds`; both UNVERIFIABLE.

## Installation

```bash
# Local (from this repo)
specify extension add ./extension

# Verify
specify extension list | grep contract-guard
```

Python 3.9+ with `PyYAML` and `jsonschema` (offline-installable).

## Graceful degradation

Any input problem yields `UNVERIFIABLE` (exit 2) with the reason — the extension never silently reports PASS when it cannot verify safety.

## Reports

Written to `<feature_dir>/reports/contract-guard-report.{json,md}` plus a stdout summary. Reports contain only the minimum locating/judging info — no examples, PII, internal hostnames, or secret placeholders.
