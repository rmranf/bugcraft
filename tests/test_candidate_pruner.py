import unittest

from experiments.ours_lite.candidate_pruner import CandidatePruner
from experiments.ours_lite.config import LiteConfig
from experiments.ours_lite.cts_lite import CTSLite
from experiments.ours_lite.schemas import ProbeExecutionResult, ProbeStatus


class CandidatePrunerTest(unittest.TestCase):
    def test_uncertainty_keeps_full_execution_when_all_probes_no_crash(self) -> None:
        pruner = CandidatePruner(LiteConfig())
        cts = CTSLite(bug_id="MC-X", uncertainties=["sequence importance unclear"])
        results = [ProbeExecutionResult(probe_id="p1", status=ProbeStatus.NO_CRASH)]

        decision = pruner.decide(cts, results)

        self.assertTrue(decision.should_run_full)
        self.assertIn("uncertainties", decision.pruning_reason)


if __name__ == "__main__":
    unittest.main()
