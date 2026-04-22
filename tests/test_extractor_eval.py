import unittest
import json
from pathlib import Path

from experiments.ours_lite.extractor_eval import DEFAULT_BUG_IDS, run_extractor_eval


class ExtractorEvalTest(unittest.TestCase):
    def test_eval_writes_summary_with_disabled_llm(self) -> None:
        records, output_path = run_extractor_eval(
            "tests/fixtures/configs/no_llm_config.yaml",
            DEFAULT_BUG_IDS,
        )
        self.assertEqual(len(records), 3)
        self.assertTrue(output_path.exists())
        self.assertTrue(all(record.bug_id for record in records))
        summary = json.loads(Path(output_path).read_text(encoding="utf-8"))
        self.assertIn("metrics", summary)
        self.assertIn("uncertainty_non_zero_rate", summary["metrics"])
        self.assertIn("order_over_assertion_rate", summary["metrics"])
        self.assertIn("uncertainty_generic_rate", summary["metrics"])
        self.assertIn("comment_drift_flag_rate", summary["metrics"])
        self.assertIn("descriptor_probe_possible_rate", summary["metrics"])
        self.assertIn("order_signal_type", summary["records"][0])

    def test_dataset_source_can_discover_live_bug_reports(self) -> None:
        records, output_path = run_extractor_eval(
            "tests/fixtures/configs/no_llm_config.yaml",
            [],
            source="dataset",
            sample_size=2,
            sample_seed=7,
        )
        self.assertEqual(len(records), 2)
        summary = json.loads(Path(output_path).read_text(encoding="utf-8"))
        self.assertEqual(summary["source"], "dataset")
        self.assertEqual(summary["candidate_pool_size"], 86)
        self.assertEqual(summary["num_comparable"], 0)


if __name__ == "__main__":
    unittest.main()
