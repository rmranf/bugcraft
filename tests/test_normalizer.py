import unittest

from experiments.ours_lite.cts_lite import CTSLite
from experiments.ours_lite.normalizer import CTSLiteNormalizer


class CTSLiteNormalizerTest(unittest.TestCase):
    def test_normalizer_collapses_common_surface_forms(self) -> None:
        normalizer = CTSLiteNormalizer()
        cts = CTSLite(
            bug_id="MC-X",
            entities=["bees", "the player"],
            ui_states=["inventory is open"],
            environment_states=["while underwater"],
            actions=["open the inventory"],
        )

        normalized, _ = normalizer.normalize(cts)

        self.assertEqual(normalized.entities, ["bee", "player"])
        self.assertEqual(normalized.ui_states, ["inventory_open"])
        self.assertEqual(normalized.environment_states, ["underwater"])
        self.assertEqual(normalized.actions, ["open_inventory"])

    def test_ambiguous_actions_move_to_uncertainties(self) -> None:
        normalizer = CTSLiteNormalizer()
        cts = CTSLite(
            bug_id="MC-X",
            actions=["interact with"],
        )

        normalized, _ = normalizer.normalize(cts)

        self.assertEqual(normalized.actions, [])
        self.assertIn("interact type unclear", normalized.uncertainties)


if __name__ == "__main__":
    unittest.main()
