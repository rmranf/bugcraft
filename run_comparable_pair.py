from __future__ import annotations

import argparse

from experiments.common.comparable_pair_runner import run_comparable_pair
from experiments.common.interactive_runner import (
    AUTOMATIC_SHARED_RUNNER,
    EXECUTION_ENVIRONMENT_CLASS_CHOICES,
    FOREGROUND_BOOTSTRAP_STRATEGY_CHOICES,
    OPERATOR_ASSIST_CHOICES,
    RUNNER_MODE_CHOICES,
)


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Option A orchestration wrapper. Runs baseline and ours-lite sequentially "
            "through the official comparable entrypoints under the same runner contract."
        )
    )
    parser.add_argument(
        "--config",
        default="experiments/configs/config.yaml",
        help="Path to config.yaml",
    )
    parser.add_argument(
        "--profile",
        default="B0_H",
        help="Baseline profile for the baseline child run.",
    )
    parser.add_argument(
        "--bug-ids",
        nargs="*",
        default=None,
        help="Optional subset of bug ids to run in both child runs.",
    )
    parser.add_argument(
        "--runner-mode",
        default=AUTOMATIC_SHARED_RUNNER,
        choices=RUNNER_MODE_CHOICES,
        help="Runner mode forwarded to both child runs.",
    )
    parser.add_argument(
        "--require-comparable-runner",
        action="store_true",
        help="Forward comparable-runner readiness enforcement to both child runs.",
    )
    parser.add_argument(
        "--operator-assist",
        default="none",
        choices=OPERATOR_ASSIST_CHOICES,
        help="Declare operator assistance mode. Comparable candidates must use none.",
    )
    parser.add_argument(
        "--execution-environment-class",
        default="unspecified_local",
        choices=EXECUTION_ENVIRONMENT_CLASS_CHOICES,
        help="Declare the execution-environment class shared by both child runs.",
    )
    parser.add_argument(
        "--execution-environment-label",
        default="",
        help="Optional human-readable label for the approved execution environment candidate, such as a VM or test machine name.",
    )
    parser.add_argument(
        "--foreground-bootstrap-strategy",
        default="none",
        choices=FOREGROUND_BOOTSTRAP_STRATEGY_CHOICES,
        help="Optional policy-neutral foreground bootstrap strategy applied before child readiness gating. Default is none under comparable environment definition v3.",
    )
    parser.add_argument(
        "--label",
        default=None,
        help="Optional label for the pair output directory.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Write pair manifest and planned child commands without executing them.",
    )
    args = parser.parse_args()

    manifest_path = run_comparable_pair(
        config_path=args.config,
        bug_ids=args.bug_ids,
        baseline_profile=args.profile,
        runner_mode=args.runner_mode,
        require_comparable_runner=args.require_comparable_runner,
        operator_assist=args.operator_assist,
        execution_environment_class=args.execution_environment_class,
        execution_environment_label=args.execution_environment_label,
        foreground_bootstrap_strategy=args.foreground_bootstrap_strategy,
        label=args.label,
        dry_run=args.dry_run,
    )
    print(f"Pair manifest written to: {manifest_path}")


if __name__ == "__main__":
    main()
