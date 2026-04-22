from __future__ import annotations

from typing import Iterable

from experiments.ours_lite.config import LiteConfig
from experiments.ours_lite.cts_lite import CTSLite
from experiments.ours_lite.schemas import (
    PruningDecision,
    ProbeExecutionResult,
    ProbeStatus,
)


class CandidatePruner:
    SCORE_MAP = {
        ProbeStatus.CRASH: 3,
        ProbeStatus.NO_CRASH: -2,
        ProbeStatus.TIMEOUT: -1,
        ProbeStatus.INVALID_SETUP: -1,
        ProbeStatus.SKIPPED: 0,
    }

    def __init__(self, config: LiteConfig):
        self.config = config
        self.uncertainty_penalty = 2

    def decide(
        self,
        candidates: CTSLite,
        probe_results: Iterable[ProbeExecutionResult],
        probe_generation_failed: bool = False,
    ) -> PruningDecision:
        results = list(probe_results)
        if probe_generation_failed:
            return PruningDecision(True, 0, "Probe generation failed, so full execution proceeds.")
        if not results:
            return PruningDecision(True, 0, "No probes available, so full execution proceeds.")

        statuses = [result.status for result in results]
        if all(status == ProbeStatus.INVALID_SETUP for status in statuses):
            return PruningDecision(True, -len(results), "All probes were invalid_setup, so fallback to full execution.")
        if all(status == ProbeStatus.NO_CRASH for status in statuses):
            score = sum(self.SCORE_MAP[status] for status in statuses)
            if candidates.uncertainties:
                adjusted_score = score + self.uncertainty_penalty
                return PruningDecision(
                    True,
                    adjusted_score,
                    "All probes returned no_crash, but unresolved uncertainties keep full execution enabled.",
                )
            return PruningDecision(False, score, "All probes returned no_crash, so full execution is skipped.")

        score = sum(self.SCORE_MAP[status] for status in statuses)
        if candidates.uncertainties:
            score += self.uncertainty_penalty
        should_run = score >= self.config.pruning_threshold or candidates.count() == 0
        reason = (
            f"Score {score} >= threshold {self.config.pruning_threshold}."
            if should_run
            else f"Score {score} < threshold {self.config.pruning_threshold}."
        )
        if candidates.uncertainties:
            reason += f" Uncertainty bonus applied for {len(candidates.uncertainties)} unresolved trigger details."
        return PruningDecision(should_run, score, reason)
