from __future__ import annotations

import time
from typing import List

from experiments.ours_lite.config import LiteConfig
from experiments.ours_lite.logging_utils import get_logger
from experiments.ours_lite.schemas import BugContext, Probe, ProbeExecutionResult, ProbeStatus
from experiments.ours_lite.utils.timeout_utils import run_with_timeout
from experiments.common.failure_taxonomy import build_failure_info


logger = get_logger("ours_lite.probe_executor")


class ProbeExecutor:
    def __init__(self, config: LiteConfig):
        self.config = config

    def execute(self, bug_context: BugContext, probe: Probe) -> ProbeExecutionResult:
        started_at = time.perf_counter()
        try:
            raw_output, status = run_with_timeout(
                self._simulate_probe_run,
                self.config.probe_timeout_sec,
                bug_context,
                probe,
            )
            return ProbeExecutionResult(
                probe_id=probe.probe_id,
                status=status,
                raw_output=raw_output,
                elapsed_time_sec=time.perf_counter() - started_at,
            )
        except TimeoutError:
            logger.warning("Probe %s timed out.", probe.probe_id)
            return ProbeExecutionResult(
                probe_id=probe.probe_id,
                status=ProbeStatus.TIMEOUT,
                raw_output="",
                elapsed_time_sec=time.perf_counter() - started_at,
                error_message="Probe execution timeout",
                failure_info=build_failure_info(
                    failure_stage="probe_execution",
                    failure_type="timeout",
                    failure_code="probe_timeout",
                    failure_message="Probe execution timeout",
                    failure_source="ours_lite.probe_executor",
                ).to_dict(),
            )
        except Exception as exc:
            logger.exception("Probe %s failed with invalid setup: %s", probe.probe_id, exc)
            return ProbeExecutionResult(
                probe_id=probe.probe_id,
                status=ProbeStatus.INVALID_SETUP,
                raw_output="",
                elapsed_time_sec=time.perf_counter() - started_at,
                error_message=str(exc),
                failure_info=build_failure_info(
                    failure_stage="probe_execution",
                    failure_type="setup",
                    failure_code="invalid_probe_setup",
                    failure_message=str(exc),
                    failure_source="ours_lite.probe_executor",
                ).to_dict(),
            )

    def execute_many(self, bug_context: BugContext, probes: List[Probe]) -> List[ProbeExecutionResult]:
        return [self.execute(bug_context, probe) for probe in probes]

    def _simulate_probe_run(self, bug_context: BugContext, probe: Probe) -> tuple[str, ProbeStatus]:
        """
        Scaffold placeholder for the real cheap probe adapter.
        Until a real adapter exists, report INVALID_SETUP so the pipeline
        conservatively falls back to full execution instead of silently pruning.
        """
        if not probe.short_setup_instruction.strip():
            raise ValueError("Probe setup instruction is empty.")
        time.sleep(0.01)
        return (
            f"Probe scaffold executed for {bug_context.bug_id}: "
            f"{probe.probe_id} [{probe.probe_type.value}]"
        ), ProbeStatus.INVALID_SETUP
