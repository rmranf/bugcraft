from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Dict, Iterable, List, Tuple

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns


METRIC_KEYS = [
    "uncertainty_non_zero_rate",
    "uncertainty_usefulness_rate",
    "uncertainty_generic_rate",
    "comment_drift_flag_rate",
    "descriptor_probe_possible_rate",
    "unsupported_strong_claim_rate",
    "over_specificity_rate",
    "role_vs_identity_confusion_rate",
    "order_over_assertion_rate",
]


def load_extractor_eval(path: str | Path) -> Dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


def parse_labeled_paths(items: Iterable[str]) -> List[Tuple[str, Path]]:
    labeled: List[Tuple[str, Path]] = []
    for item in items:
        if "=" not in item:
            raise ValueError(f"Expected LABEL=PATH format, got: {item}")
        label, raw_path = item.split("=", 1)
        labeled.append((label, Path(raw_path)))
    return labeled


def build_metrics_frame(labeled_paths: List[Tuple[str, Path]]) -> pd.DataFrame:
    rows = []
    for label, path in labeled_paths:
        payload = load_extractor_eval(path)
        metrics = payload.get("metrics", {})
        row = {"label": label, "path": str(path)}
        row.update({key: metrics.get(key) for key in METRIC_KEYS})
        row["num_total"] = payload.get("num_total")
        row["candidate_pool_size"] = payload.get("candidate_pool_size")
        rows.append(row)
    return pd.DataFrame(rows)


def plot_metric_comparison(df: pd.DataFrame, output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    long_df = df.melt(
        id_vars=["label"],
        value_vars=[key for key in METRIC_KEYS if key in df.columns],
        var_name="metric",
        value_name="value",
    )
    plt.figure(figsize=(14, 6))
    sns.barplot(data=long_df, x="metric", y="value", hue="label")
    plt.xticks(rotation=35, ha="right")
    plt.ylim(0, 1)
    plt.tight_layout()
    plt.savefig(output_dir / "extractor_metric_comparison.png", dpi=180)
    plt.close()


def plot_uncertainty_categories(payload: Dict, output_dir: Path, label: str) -> None:
    records = payload.get("records", [])
    counts: Dict[str, int] = {}
    for record in records:
        for category in record.get("uncertainty_categories") or []:
            counts[category] = counts.get(category, 0) + 1
    if not counts:
        return
    series = pd.Series(counts).sort_values(ascending=False)
    plt.figure(figsize=(8, 4))
    sns.barplot(x=series.index, y=series.values)
    plt.title(f"Uncertainty Categories: {label}")
    plt.ylabel("count")
    plt.tight_layout()
    plt.savefig(output_dir / f"{label}_uncertainty_categories.png", dpi=180)
    plt.close()


def load_execution_spotcheck_csv(path: str | Path) -> pd.DataFrame:
    return pd.read_csv(path)


def plot_execution_success_by_label(df: pd.DataFrame, output_dir: Path) -> None:
    if df.empty or "descriptor_label" not in df.columns or "execution_success" not in df.columns:
        return
    local = df.copy()
    local["execution_success_num"] = local["execution_success"].map(
        {"Y": 1, "N": 0, "y": 1, "n": 0, True: 1, False: 0}
    )
    summary = (
        local.groupby("descriptor_label", dropna=False)["execution_success_num"]
        .mean()
        .reset_index()
        .fillna(0)
    )
    plt.figure(figsize=(6, 4))
    sns.barplot(data=summary, x="descriptor_label", y="execution_success_num")
    plt.ylim(0, 1)
    plt.ylabel("execution success rate")
    plt.tight_layout()
    plt.savefig(output_dir / "execution_success_by_descriptor_label.png", dpi=180)
    plt.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Build comparison tables and plots for BugCraft results.")
    parser.add_argument(
        "--extractor-eval",
        nargs="+",
        required=True,
        help="One or more LABEL=PATH items for extractor eval JSON files.",
    )
    parser.add_argument(
        "--execution-csv",
        default=None,
        help="Optional execution spot-check CSV for descriptor-label comparison.",
    )
    parser.add_argument(
        "--output-dir",
        default="experiments/results_analysis",
        help="Directory for generated comparison artifacts.",
    )
    args = parser.parse_args()

    output_dir = Path(args.output_dir)
    labeled_paths = parse_labeled_paths(args.extractor_eval)
    metrics_df = build_metrics_frame(labeled_paths)
    output_dir.mkdir(parents=True, exist_ok=True)
    metrics_df.to_csv(output_dir / "extractor_metrics_comparison.csv", index=False, encoding="utf-8-sig")
    plot_metric_comparison(metrics_df, output_dir)

    for label, path in labeled_paths:
        plot_uncertainty_categories(load_extractor_eval(path), output_dir, label)

    if args.execution_csv:
        execution_df = load_execution_spotcheck_csv(args.execution_csv)
        plot_execution_success_by_label(execution_df, output_dir)


if __name__ == "__main__":
    main()
