from __future__ import annotations

import argparse
import os
from pathlib import Path

from experiments.common.interactive_runner import (
    AUTOMATIC_SHARED_RUNNER,
    EXECUTION_ENVIRONMENT_CLASS_CHOICES,
    FOREGROUND_BOOTSTRAP_STRATEGY_CHOICES,
    OPERATOR_ASSIST_CHOICES,
    RUNNER_MODE_CHOICES,
)
from experiments.common.endpoint_resolver import normalize_config_path


EXECUTOR_HARNESS_V1_CHOICES = ("on", "off")
EXECUTOR_HARNESS_V2_CHOICES = ("on", "off")
S2R_HARNESS_V1_CHOICES = ("on", "off")
PLANNER_GUIDANCE_LOOP_CHOICES = ("on", "off")
UNIFIED_ACTION_HARNESS_CHOICES = ("on", "off")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run BugCraft ours-lite pipeline.")
    parser.add_argument(
        "--config",
        default="experiments/configs/config.yaml",
        help="Path to config.yaml",
    )
    parser.add_argument(
        "--bug-ids",
        nargs="*",
        default=None,
        help="Optional subset of bug ids to run.",
    )
    parser.add_argument(
        "--skip-step-synth",
        action="store_true",
        help="Skip step synthesis and run from cached raw_context.json plus steps artifact (steps/steps.json preferred).",
    )
    parser.add_argument(
        "--raw-context-json",
        default=None,
        help="Path to cached raw_context.json for executor-only runs.",
    )
    parser.add_argument(
        "--steps-json",
        default=None,
        help="Path to cached steps artifact JSON for executor-only runs.",
    )
    parser.add_argument(
        "--runner-mode",
        default=AUTOMATIC_SHARED_RUNNER,
        choices=RUNNER_MODE_CHOICES,
        help="Execution runner mode. Use automatic_shared_runner for comparable candidates.",
    )
    parser.add_argument(
        "--require-comparable-runner",
        action="store_true",
        help="Abort before execution unless the current session satisfies comparable runner readiness.",
    )
    parser.add_argument(
        "--operator-assist",
        default="none",
        choices=OPERATOR_ASSIST_CHOICES,
        help="Declare whether operator foreground/window assistance is expected. Comparable runs must use none.",
    )
    parser.add_argument(
        "--execution-environment-class",
        default="dedicated_test_machine",
        choices=EXECUTION_ENVIRONMENT_CLASS_CHOICES,
        help="Declare the execution-environment class for provenance. Use dedicated_test_machine or dedicated_vm for Option A candidates.",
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
        help="Optional policy-neutral foreground bootstrap strategy to run before readiness gating.",
    )
    parser.add_argument(
        "--executor-harness-v1",
        default="on",
        choices=EXECUTOR_HARNESS_V1_CHOICES,
        help="Toggle executor harness v1 hooks for baseline-vs-harness comparisons.",
    )
    parser.add_argument(
        "--executor-harness-v2",
        default="off",
        choices=EXECUTOR_HARNESS_V2_CHOICES,
        help="Toggle executor harness v2 hooks for harness-v2 comparisons.",
    )
    parser.add_argument(
        "--s2r-harness-v1",
        default="on",
        choices=S2R_HARNESS_V1_CHOICES,
        help="Toggle S2R harness v1 plan validation before execution.",
    )
    parser.add_argument(
        "--planner-guidance-loop",
        default="off",
        choices=PLANNER_GUIDANCE_LOOP_CHOICES,
        help="Toggle optional planner-guidance regeneration before S2R (keep off for main eval; on for ablation/rescue).",
    )
    parser.add_argument(
        "--unified-action-harness",
        default="off",
        choices=UNIFIED_ACTION_HARNESS_CHOICES,
        help="Toggle menu-first Unified Action Harness inside executor harness v2.",
    )
    args = parser.parse_args()

    resolved_config_path = normalize_config_path(args.config)
    os.environ["BUGCRAFT_CONFIG_PATH"] = resolved_config_path
    os.environ["BUGCRAFT_RUNTIME_FOREGROUND_BOOTSTRAP_STRATEGY"] = args.foreground_bootstrap_strategy
    os.environ["BUGCRAFT_EXECUTOR_HARNESS_V1_ENABLED"] = "1" if args.executor_harness_v1 == "on" else "0"
    os.environ["BUGCRAFT_EXECUTOR_HARNESS_V2_ENABLED"] = "1" if args.executor_harness_v2 == "on" else "0"
    os.environ["BUGCRAFT_S2R_HARNESS_V1_ENABLED"] = "1" if args.s2r_harness_v1 == "on" else "0"
    os.environ["BUGCRAFT_PLANNER_GUIDANCE_LOOP_ENABLED"] = "1" if args.planner_guidance_loop == "on" else "0"
    os.environ["BUGCRAFT_UNIFIED_ACTION_HARNESS_ENABLED"] = "1" if args.unified_action_harness == "on" else "0"

    from experiments.ours_lite.config import load_config
    from experiments.ours_lite.pipeline import LitePipelineRunner

    config = load_config(args.config)
    runner = LitePipelineRunner(
        config,
        runner_mode=args.runner_mode,
        require_comparable_runner=args.require_comparable_runner,
        operator_assist=args.operator_assist,
        execution_environment_class=args.execution_environment_class,
        execution_environment_label=args.execution_environment_label,
        foreground_bootstrap_strategy=args.foreground_bootstrap_strategy,
    )
    if args.skip_step_synth:
        if not args.steps_json and not args.raw_context_json:
            raise SystemExit("--skip-step-synth requires --raw-context-json or --steps-json.")
        runner.run_cached_context(
            raw_context_json_path=args.raw_context_json or str(Path(args.steps_json).with_name("raw_context.json")),
            steps_json_path=args.steps_json,
        )
        return
    runner.run(args.bug_ids)


if __name__ == "__main__":
    main()
