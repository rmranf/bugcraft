from __future__ import annotations

import argparse
import collections
import csv
import json
import math
from pathlib import Path
from typing import Any


DEFAULT_INVALID_FAILURE_CODES = (
    "window_not_foreground",
    "reflection_parse_failed",
    "thought_action_parse_failed",
    "contract_mismatch",
)

DEFAULT_INVALID_FAILURE_SUBTYPES = (
    "no_foreground_window",
    "write_empty_string_argument",
)


def _read_rows(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def _write_csv(path: Path, *, fieldnames: list[str], rows: list[dict[str, Any]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def _quantile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(float(value) for value in values)
    if len(ordered) == 1:
        return ordered[0]
    index = max(0, min(len(ordered) - 1, math.ceil(q * len(ordered)) - 1))
    return ordered[index]


def _is_true(value: str) -> bool:
    return str(value).strip().lower() == "true"


def _invalid_reasons(
    row: dict[str, str],
    *,
    invalid_failure_codes: set[str],
    invalid_failure_subtypes: set[str],
) -> list[str]:
    reasons: list[str] = []
    for side in ("baseline", "treatment"):
        failure_code = (row.get(f"{side}_failure_code") or "").strip()
        failure_subtype = (row.get(f"{side}_failure_subtype") or "").strip()
        if failure_code in invalid_failure_codes:
            reasons.append(f"{side}:{failure_code}")
        if failure_subtype in invalid_failure_subtypes:
            reasons.append(f"{side}:{failure_subtype}")
    return reasons


def _clean_subset_summary(
    rows: list[dict[str, str]],
    *,
    invalid_failure_codes: set[str],
    invalid_failure_subtypes: set[str],
) -> tuple[list[dict[str, str]], list[dict[str, str]], dict[str, Any]]:
    clean_rows: list[dict[str, str]] = []
    invalid_rows: list[dict[str, str]] = []

    for row in rows:
        reasons = _invalid_reasons(
            row,
            invalid_failure_codes=invalid_failure_codes,
            invalid_failure_subtypes=invalid_failure_subtypes,
        )
        if reasons:
            invalid_rows.append(
                {
                    "bug_id": row.get("bug_id", ""),
                    "context_source": row.get("context_source", ""),
                    "profile_name": row.get("profile_name", ""),
                    "invalid_reasons": "|".join(reasons),
                    "baseline_failure_code": row.get("baseline_failure_code", ""),
                    "treatment_failure_code": row.get("treatment_failure_code", ""),
                    "baseline_failure_subtype": row.get("baseline_failure_subtype", ""),
                    "treatment_failure_subtype": row.get("treatment_failure_subtype", ""),
                }
            )
        else:
            clean_rows.append(row)

    runtime_overheads = [float(row.get("runtime_overhead_sec") or 0.0) for row in clean_rows]
    runtime_ratios = [float(row.get("runtime_overhead_ratio") or 0.0) for row in clean_rows]
    baseline_success_count = sum(_is_true(row.get("baseline_success", "")) for row in clean_rows)
    treatment_success_count = sum(_is_true(row.get("treatment_success", "")) for row in clean_rows)
    loop_reduced_count = sum(_is_true(row.get("loop_reduced", "")) for row in clean_rows)

    aggregate = {
        "clean_subset_size": len(clean_rows),
        "invalid_subset_size": len(invalid_rows),
        "invalid_failure_codes": sorted(invalid_failure_codes),
        "invalid_failure_subtypes": sorted(invalid_failure_subtypes),
        "clean_bug_ids": [row.get("bug_id", "") for row in clean_rows],
        "invalid_bug_ids": [row.get("bug_id", "") for row in invalid_rows],
        "baseline_success_count": baseline_success_count,
        "treatment_success_count": treatment_success_count,
        "success_delta": treatment_success_count - baseline_success_count,
        "loop_reduced_count": loop_reduced_count,
        "baseline_failure_counts": dict(
            collections.Counter((row.get("baseline_failure_code") or "success") for row in clean_rows)
        ),
        "treatment_failure_counts": dict(
            collections.Counter((row.get("treatment_failure_code") or "success") for row in clean_rows)
        ),
        "runtime_overhead_sec": {
            "median": round(_quantile(runtime_overheads, 0.5), 3),
            "p90": round(_quantile(runtime_overheads, 0.9), 3),
            "min": round(min(runtime_overheads, default=0.0), 3),
            "max": round(max(runtime_overheads, default=0.0), 3),
        },
        "runtime_overhead_ratio": {
            "median": round(_quantile(runtime_ratios, 0.5), 4),
            "p90": round(_quantile(runtime_ratios, 0.9), 4),
            "min": round(min(runtime_ratios, default=0.0), 4),
            "max": round(max(runtime_ratios, default=0.0), 4),
        },
    }
    return clean_rows, invalid_rows, aggregate


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Split A/B comparison results into clean subset vs infra/parser-invalid runs."
    )
    parser.add_argument(
        "--summary-csv",
        required=True,
        help="Path to the compare_s2r_execution_harness summary.csv file.",
    )
    parser.add_argument(
        "--output-dir",
        default=None,
        help="Optional output directory. Defaults to the summary.csv parent directory.",
    )
    parser.add_argument(
        "--invalid-failure-codes",
        nargs="*",
        default=list(DEFAULT_INVALID_FAILURE_CODES),
        help="Failure codes that invalidate a run for clean-subset analysis.",
    )
    parser.add_argument(
        "--invalid-failure-subtypes",
        nargs="*",
        default=list(DEFAULT_INVALID_FAILURE_SUBTYPES),
        help="Failure subtypes that invalidate a run for clean-subset analysis.",
    )
    args = parser.parse_args()

    summary_csv = Path(args.summary_csv).resolve()
    output_dir = Path(args.output_dir).resolve() if args.output_dir else summary_csv.parent.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

    rows = _read_rows(summary_csv)
    clean_rows, invalid_rows, aggregate = _clean_subset_summary(
        rows,
        invalid_failure_codes=set(args.invalid_failure_codes),
        invalid_failure_subtypes=set(args.invalid_failure_subtypes),
    )

    _write_csv(output_dir / "clean_subset.csv", fieldnames=list(rows[0].keys()) if rows else [], rows=clean_rows)
    _write_csv(
        output_dir / "infra_invalid_runs.csv",
        fieldnames=[
            "bug_id",
            "context_source",
            "profile_name",
            "invalid_reasons",
            "baseline_failure_code",
            "treatment_failure_code",
            "baseline_failure_subtype",
            "treatment_failure_subtype",
        ],
        rows=invalid_rows,
    )
    with (output_dir / "clean_subset_summary.json").open("w", encoding="utf-8") as handle:
        json.dump(aggregate, handle, indent=2)

    print(str(output_dir))


if __name__ == "__main__":
    main()
