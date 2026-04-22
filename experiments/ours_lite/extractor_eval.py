from __future__ import annotations

import argparse
import json
import random
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from backtrace import backtrace
from experiments.ours_lite.config import load_config
from experiments.ours_lite.cts_lite import CTSLite
from experiments.ours_lite.llm_client import build_llm_client
from experiments.ours_lite.logging_utils import ensure_dir, get_logger, write_json
from experiments.ours_lite.normalizer import CTSLiteNormalizer
from experiments.ours_lite.baseline_bridge import find_issue_json_files
from experiments.ours_lite.trigger_extractor import TriggerExtractor


logger = get_logger("ours_lite.extractor_eval")


FIXTURE_ROOT = Path("tests/fixtures")
DEFAULT_BUG_IDS = ["MC-154668", "MC-161882", "MC-161902"]
ROLE_LIKE_ENTITY_TERMS = {
    "passenger",
    "rider",
    "driver",
    "target",
    "attacker",
    "victim",
    "entity",
    "mob",
}
GENERIC_UNCERTAINTY_TERMS = {
    "unclear",
    "unknown",
    "may vary",
    "possible",
    "possibly",
    "speculative",
    "not provided",
}
COMMENT_DRIFT_HINTS = {
    "comment",
    "comments",
    "same issue",
    "also",
    "alternative",
    "another",
    "renamed",
}


@dataclass
class ExtractorEvalRecord:
    bug_id: str
    report_path: str
    expected_path: str
    comparison_available: bool
    actual: Dict[str, Any]
    normalized: Dict[str, Any]
    expected: Dict[str, Any]
    matches: bool
    normalized_matches: bool
    differing_fields: List[str]
    normalized_differing_fields: List[str]
    llm_backend: str
    llm_model_name: str
    normalization_report: Dict[str, Any]
    raw_response: str = ""
    retry_raw_response: str = ""
    used_retry: bool = False
    validation_error: str = ""
    uncertainty_non_zero: bool = False
    ambiguity_expected: bool = False
    uncertainty_useful: bool = False
    uncertainty_categories: List[str] = None
    uncertainty_generic_count: int = 0
    uncertainty_generic_flags: List[str] = None
    asserted_descriptor_count: int = 0
    unsupported_strong_claims: List[str] = None
    unsupported_strong_claim_count: int = 0
    over_specificity_flags: List[str] = None
    over_specificity_count: int = 0
    role_vs_identity_confusions: List[str] = None
    role_vs_identity_confusion_count: int = 0
    order_signal_type: str = "none"
    order_reason_short: str = ""
    order_over_asserted: bool = False
    comment_drift_flags: List[str] = None
    comment_drift_flag_count: int = 0
    probe_possible: bool = False
    normalization_collapse_gain: int = 0
    error: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def _read_expected_cts(bug_id: str) -> Dict[str, Any]:
    expected_path = FIXTURE_ROOT / "ctslite_expected" / f"{bug_id}.json"
    return json.loads(expected_path.read_text(encoding="utf-8"))


def _read_bug_report_text(bug_id: str) -> str:
    report_path = FIXTURE_ROOT / "bug_reports" / f"{bug_id}.txt"
    return report_path.read_text(encoding="utf-8")


def _read_live_bug_report_text(issue_json_path: str) -> tuple[str, Optional[str]]:
    _, final_state, comments, _ = backtrace(issue_json_path, None, None, True)
    title = final_state["summary"]
    description = final_state["description"]
    versions = final_state.get("versions", [])
    version = None
    if versions:
        version = versions[0]["name"].removeprefix("Minecraft").strip()

    bug_report_text = (
        f"Version: {version or 'unknown'}\n"
        f"Title: {title}\n"
        f"Description: {description}"
    )
    for index, comment in enumerate([comment["body"] for comment in comments], start=1):
        bug_report_text += f"\nComment {index}: {comment}\n"
    return bug_report_text, version


def _discover_dataset_issue_json_paths(root_folder: str) -> Dict[str, str]:
    issue_json_paths, _ = find_issue_json_files(root_folder)
    return {
        Path(path).parent.name: path
        for path in sorted(issue_json_paths)
    }


def _sample_bug_ids(bug_ids: List[str], sample_size: Optional[int], sample_seed: int) -> List[str]:
    if sample_size is None or sample_size <= 0 or sample_size >= len(bug_ids):
        return bug_ids
    rng = random.Random(sample_seed)
    return sorted(rng.sample(bug_ids, sample_size))


def _diff_fields(expected: Dict[str, Any], actual: Dict[str, Any]) -> List[str]:
    differing: List[str] = []
    for key in sorted(set(expected) | set(actual)):
        if expected.get(key) != actual.get(key):
            differing.append(key)
    return differing


def _detect_uncertainty_categories(uncertainties: List[str]) -> List[str]:
    categories = set()
    for item in uncertainties:
        text = item.lower()
        if "action" in text or "interact" in text:
            categories.add("action")
        if "entity" in text or "identity" in text or "passenger" in text:
            categories.add("entity")
        if "state" in text or "inventory" in text or "effect" in text:
            categories.add("state")
        if "sequence" in text or "order" in text:
            categories.add("sequence")
    return sorted(categories)


def _collect_generic_uncertainties(uncertainties: List[str]) -> List[str]:
    generic: List[str] = []
    for item in uncertainties:
        text = item.lower()
        if any(term in text for term in GENERIC_UNCERTAINTY_TERMS):
            generic.append(item)
    return generic


def _count_asserted_descriptors(cts: Dict[str, Any]) -> int:
    total = 0
    for key in ["entities", "items", "ui_states", "environment_states", "actions"]:
        total += len(cts.get(key, []))
    if cts.get("order_sensitive") is True:
        total += 1
    return total


def _collect_unsupported_strong_claims(expected: Dict[str, Any], actual: Dict[str, Any]) -> List[str]:
    claims: List[str] = []
    for key in ["entities", "items", "ui_states", "environment_states", "actions"]:
        expected_values = set(expected.get(key, []))
        for value in actual.get(key, []):
            if value not in expected_values:
                claims.append(f"{key}:{value}")
    if actual.get("order_sensitive") is True and expected.get("order_sensitive") is not True:
        claims.append("order_sensitive:true")
    return claims


def _collect_over_specificity_flags(expected: Dict[str, Any], actual: Dict[str, Any]) -> List[str]:
    flags: List[str] = []
    expected_uncertainties = " ".join(expected.get("uncertainties", [])).lower()
    if "identity unclear" in expected_uncertainties or "possibly" in expected_uncertainties:
        for entity in actual.get("entities", []):
            if entity not in expected.get("entities", []):
                flags.append(f"entity:{entity}")
    if "interaction type unclear" in expected_uncertainties:
        for action in actual.get("actions", []):
            if action not in expected.get("actions", []):
                flags.append(f"action:{action}")
    return flags


def _collect_role_vs_identity_confusions(actual: Dict[str, Any], expected: Dict[str, Any]) -> List[str]:
    flags: List[str] = []
    expected_entities = set(expected.get("entities", []))
    for entity in actual.get("entities", []):
        if entity in ROLE_LIKE_ENTITY_TERMS and entity not in expected_entities:
            flags.append(entity)
    return flags


def _compute_order_signal(expected: Dict[str, Any], actual: Dict[str, Any]) -> Tuple[str, str, bool]:
    expected_uncertainties = " ".join(expected.get("uncertainties", [])).lower()
    expected_order = expected.get("order_sensitive")
    actual_order = actual.get("order_sensitive")
    if expected_order is True:
        signal_type = "explicit"
        reason = "fixture expects order sensitivity"
    elif "sequence" in expected_uncertainties or "order" in expected_uncertainties:
        signal_type = "implied"
        reason = "fixture marks sequence ambiguity"
    else:
        signal_type = "none"
        reason = "no sequence evidence in fixture"
    over_asserted = actual_order is True and expected_order is not True
    return signal_type, reason, over_asserted


def _collect_comment_drift_flags(report_text: str, normalized: Dict[str, Any]) -> List[str]:
    flags: List[str] = []
    lower_text = report_text.lower()
    comments_index = lower_text.find("\ncomment 1:")
    description_text = lower_text if comments_index == -1 else lower_text[:comments_index]
    comment_text = "" if comments_index == -1 else lower_text[comments_index:]
    if not comment_text:
        return flags

    normalized_tokens = [
        *normalized.get("actions", []),
        *normalized.get("entities", []),
        *normalized.get("ui_states", []),
        *normalized.get("environment_states", []),
    ]
    for token in normalized_tokens:
        token_text = token.lower().replace("_", " ")
        if token_text and token_text in comment_text and token_text not in description_text:
            flags.append(token)
    for uncertainty in normalized.get("uncertainties", []):
        uncertainty_text = uncertainty.lower()
        if any(hint in uncertainty_text for hint in COMMENT_DRIFT_HINTS):
            flags.append(f"uncertainty:{uncertainty}")
    return sorted(set(flags))


def _is_probe_possible(normalized: Dict[str, Any]) -> bool:
    if normalized.get("actions"):
        return True
    return bool(normalized.get("ui_states") or normalized.get("environment_states"))


def run_extractor_eval(
    config_path: str,
    bug_ids: List[str],
    source: str = "fixtures",
    sample_size: Optional[int] = None,
    sample_seed: int = 42,
) -> Tuple[List[ExtractorEvalRecord], Path]:
    config = load_config(config_path)
    llm_client = build_llm_client(config)
    extractor = TriggerExtractor(llm_client)
    normalizer = CTSLiteNormalizer()

    results_dir = ensure_dir(Path(config.output_root) / "extractor_eval")
    records: List[ExtractorEvalRecord] = []
    dataset_issue_json_paths: Dict[str, str] = {}

    if source == "dataset":
        dataset_issue_json_paths = _discover_dataset_issue_json_paths(config.bug_report_root)
        if bug_ids:
            selected_bug_ids = [bug_id for bug_id in bug_ids if bug_id in dataset_issue_json_paths]
        else:
            selected_bug_ids = sorted(dataset_issue_json_paths)
        bug_ids = _sample_bug_ids(selected_bug_ids, sample_size, sample_seed)
    else:
        bug_ids = _sample_bug_ids(bug_ids, sample_size, sample_seed)

    for bug_id in bug_ids:
        if source == "dataset":
            issue_json_path = Path(dataset_issue_json_paths[bug_id])
            report_path = issue_json_path
            expected_path = Path("")
            expected = {}
            report_text, reported_version = _read_live_bug_report_text(str(issue_json_path))
            comparison_available = False
        else:
            report_path = FIXTURE_ROOT / "bug_reports" / f"{bug_id}.txt"
            expected_path = FIXTURE_ROOT / "ctslite_expected" / f"{bug_id}.json"
            expected = _read_expected_cts(bug_id)
            report_text = _read_bug_report_text(bug_id)
            reported_version = expected.get("reported_version")
            comparison_available = True

        error = ""
        try:
            actual_cts = extractor.extract(
                report_text,
                bug_id=bug_id,
                reported_version=reported_version,
            )
        except Exception as exc:  # pragma: no cover
            logger.exception("Unexpected extractor eval failure for %s: %s", bug_id, exc)
            actual_cts = CTSLite(
                bug_id=bug_id,
                reported_version=reported_version,
            )
            error = str(exc)

        actual = actual_cts.to_dict()
        normalized_cts, normalization_report = normalizer.normalize(actual_cts)
        normalized = normalized_cts.to_dict()
        differing_fields = _diff_fields(expected, actual) if comparison_available else []
        normalized_differing_fields = _diff_fields(expected, normalized) if comparison_available else []
        uncertainty_categories = _detect_uncertainty_categories(normalized.get("uncertainties", []))
        uncertainty_generic_flags = _collect_generic_uncertainties(normalized.get("uncertainties", []))
        asserted_descriptor_count = _count_asserted_descriptors(normalized)
        unsupported_strong_claims = (
            _collect_unsupported_strong_claims(expected, normalized) if comparison_available else []
        )
        over_specificity_flags = (
            _collect_over_specificity_flags(expected, normalized) if comparison_available else []
        )
        role_vs_identity_confusions = (
            _collect_role_vs_identity_confusions(normalized, expected)
            if comparison_available
            else [entity for entity in normalized.get("entities", []) if entity in ROLE_LIKE_ENTITY_TERMS]
        )
        if comparison_available:
            order_signal_type, order_reason_short, order_over_asserted = _compute_order_signal(expected, normalized)
        else:
            order_signal_type, order_reason_short, order_over_asserted = ("none", "no gold fixture available", False)
        comment_drift_flags = (
            _collect_comment_drift_flags(report_text, normalized) if source == "dataset" else []
        )
        ambiguity_expected = bool(expected.get("uncertainties")) if comparison_available else False
        uncertainty_non_zero = bool(normalized.get("uncertainties"))
        uncertainty_useful = ambiguity_expected and uncertainty_non_zero
        probe_possible = _is_probe_possible(normalized)
        normalization_collapse_gain = (
            len(differing_fields) - len(normalized_differing_fields) if comparison_available else 0
        )
        llm_backend = "disabled"
        llm_model_name = "disabled"
        if llm_client is not None:
            llm_backend, llm_model_name = llm_client.last_backend

        records.append(
            ExtractorEvalRecord(
                bug_id=bug_id,
                report_path=str(report_path),
                expected_path=str(expected_path),
                comparison_available=comparison_available,
                actual=actual,
                normalized=normalized,
                expected=expected,
                matches=comparison_available and not differing_fields,
                normalized_matches=comparison_available and not normalized_differing_fields,
                differing_fields=differing_fields,
                normalized_differing_fields=normalized_differing_fields,
                llm_backend=llm_backend,
                llm_model_name=llm_model_name,
                normalization_report=normalization_report.to_dict(),
                raw_response=extractor.last_raw_response,
                retry_raw_response=extractor.last_retry_raw_response,
                used_retry=extractor.last_used_retry,
                validation_error=extractor.last_validation_error,
                uncertainty_non_zero=uncertainty_non_zero,
                ambiguity_expected=ambiguity_expected,
                uncertainty_useful=uncertainty_useful,
                uncertainty_categories=uncertainty_categories,
                uncertainty_generic_count=len(uncertainty_generic_flags),
                uncertainty_generic_flags=uncertainty_generic_flags,
                asserted_descriptor_count=asserted_descriptor_count,
                unsupported_strong_claims=unsupported_strong_claims,
                unsupported_strong_claim_count=len(unsupported_strong_claims),
                over_specificity_flags=over_specificity_flags,
                over_specificity_count=len(over_specificity_flags),
                role_vs_identity_confusions=role_vs_identity_confusions,
                role_vs_identity_confusion_count=len(role_vs_identity_confusions),
                order_signal_type=order_signal_type,
                order_reason_short=order_reason_short,
                order_over_asserted=order_over_asserted,
                comment_drift_flags=comment_drift_flags,
                comment_drift_flag_count=len(comment_drift_flags),
                probe_possible=probe_possible,
                normalization_collapse_gain=normalization_collapse_gain,
                error=error,
            )
        )

    compare_records = [record for record in records if record.comparison_available]
    total_asserted = sum(record.asserted_descriptor_count for record in records)
    total_unsupported = sum(record.unsupported_strong_claim_count for record in records)
    total_over_specific = sum(record.over_specificity_count for record in records)
    total_role_identity_confusions = sum(record.role_vs_identity_confusion_count for record in records)
    total_generic_uncertainties = sum(record.uncertainty_generic_count for record in records)
    total_uncertainties = sum(len(record.normalized.get("uncertainties", [])) for record in records)
    total_comment_drift_flags = sum(record.comment_drift_flag_count for record in records)
    ambiguity_cases = sum(1 for record in compare_records if record.ambiguity_expected)
    summary = {
        "config_path": config_path,
        "source": source,
        "candidate_pool_size": len(dataset_issue_json_paths) if source == "dataset" else len(bug_ids),
        "bug_ids": bug_ids,
        "records": [record.to_dict() for record in records],
        "num_matches": sum(1 for record in compare_records if record.matches),
        "num_normalized_matches": sum(1 for record in compare_records if record.normalized_matches),
        "num_total": len(records),
        "num_comparable": len(compare_records),
        "metrics": {
            "uncertainty_non_zero_rate": (
                sum(1 for record in records if record.uncertainty_non_zero) / len(records)
                if records
                else 0.0
            ),
            "uncertainty_usefulness_rate": (
                sum(1 for record in records if record.uncertainty_useful) / ambiguity_cases
                if ambiguity_cases
                else 0.0
            ),
            "unsupported_strong_claim_rate": (
                total_unsupported / total_asserted if total_asserted else 0.0
            ),
            "over_specificity_rate": (
                total_over_specific / total_asserted if total_asserted else 0.0
            ),
            "role_vs_identity_confusion_rate": (
                total_role_identity_confusions / total_asserted if total_asserted else 0.0
            ),
            "order_over_assertion_rate": (
                sum(1 for record in records if record.order_over_asserted) / len(records)
                if records
                else 0.0
            ),
            "uncertainty_generic_rate": (
                total_generic_uncertainties / total_uncertainties if total_uncertainties else 0.0
            ),
            "comment_drift_flag_rate": (
                sum(1 for record in records if record.comment_drift_flag_count > 0) / len(records)
                if records
                else 0.0
            ),
            "descriptor_probe_possible_rate": (
                sum(1 for record in records if record.probe_possible) / len(records)
                if records
                else 0.0
            ),
            "normalization_collapse_gain_total": sum(
                record.normalization_collapse_gain for record in records
            ),
            "normalization_collapse_gain_avg": (
                (
                    sum(record.normalization_collapse_gain for record in compare_records) / len(compare_records)
                )
                if compare_records
                else None
            ),
        },
    }
    write_json(results_dir / "latest.json", summary)
    return records, results_dir / "latest.json"


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate CTSLite extractor on representative bugs.")
    parser.add_argument(
        "--config",
        default="experiments/configs/config.yaml",
        help="Path to config.yaml",
    )
    parser.add_argument(
        "--bug-ids",
        nargs="*",
        default=DEFAULT_BUG_IDS,
        help="Representative bug ids to evaluate.",
    )
    parser.add_argument(
        "--source",
        choices=["fixtures", "dataset"],
        default="fixtures",
        help="Use gold fixtures or live bug_reports dataset as the evaluation source.",
    )
    parser.add_argument(
        "--sample-size",
        type=int,
        default=None,
        help="Optional random sample size from the selected source.",
    )
    parser.add_argument(
        "--sample-seed",
        type=int,
        default=42,
        help="Random seed used when sample-size is provided.",
    )
    args = parser.parse_args()

    bug_ids = [] if args.source == "dataset" and args.bug_ids == DEFAULT_BUG_IDS else args.bug_ids
    records, output_path = run_extractor_eval(
        args.config,
        bug_ids,
        source=args.source,
        sample_size=args.sample_size,
        sample_seed=args.sample_seed,
    )
    for record in records:
        if record.comparison_available:
            logger.info(
                "bug=%s match=%s backend=%s model=%s differing_fields=%s",
                record.bug_id,
                record.matches,
                record.llm_backend,
                record.llm_model_name,
                record.differing_fields,
            )
        else:
            logger.info(
                "bug=%s comparison=unavailable backend=%s model=%s "
                "entities=%s actions=%s uncertainties=%s",
                record.bug_id,
                record.llm_backend,
                record.llm_model_name,
                record.normalized.get("entities", []),
                record.normalized.get("actions", []),
                record.normalized.get("uncertainties", []),
            )
    logger.info("Extractor evaluation written to %s", output_path)


if __name__ == "__main__":
    main()
