---
description: "Run OpenAPI contract compatibility check (baseline vs candidate) and emit a PASS/FAIL/UNVERIFIABLE report"
---

# Contract Guard

Compare the configured baseline OpenAPI contract against the current feature's candidate contract and report breaking changes.

## Behavior

1. Resolve configuration: `--config <path>` (default `.specify/extensions/contract-guard/contract-guard-config.yml`), with `--baseline` / `--candidate` / `--allowlist` overrides.
2. Run the checker:

   ```bash
   python3 .specify/extensions/contract-guard/scripts/python/contract_guard.py \
     --feature <FEATURE_DIR> [--config <p>] [--baseline <p>] [--candidate <p>] \
     [--allowlist <p>] [--report-dir <p>] [--generated-at <iso>]
   ```

3. Interpret the exit code (stable contract):
   - `0` = **PASS** — no breaking changes, or all breaking changes acknowledged via allowlist.
   - `1` = **FAIL** — unacknowledged breaking changes present.
   - `2` = **UNVERIFIABLE** — input missing/unparseable/unsupported form, candidate path non-unique or out-of-bounds, major-version mismatch, or an unclassifiable structural change. **Never reports PASS.**
4. Reports are written to `<FEATURE_DIR>/reports/contract-guard-report.{json,md}`; a one-line summary is printed to stdout.

## Advisory (default)

The `after_plan` hook is registered `optional: true`. Non-zero exit codes do **not** block `/plan → /tasks` — this is the **design intent** (pending the R3 runtime validation recorded in `research.md`). To enforce gating, set `block_on_fail: true` in the config, or wire CI directly on the exit code.

## Configuration

See `config-template.yml`. The candidate path MUST be a single feature-directory-relative file (no glob, no "current"/"latest" directory). Multiple matches → `candidate_ambiguous`; path escaping the feature directory → `candidate_out_of_bounds`; both yield UNVERIFIABLE.
