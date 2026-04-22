import unittest

from action_model.policy_baseline import select_annotation_indices
from experiments.common.profile_config import (
    build_capability_provenance,
    get_experiment_profile,
    resolve_step_synth_profile_name,
)


class ProfileConfigTest(unittest.TestCase):
    def test_b0_h_disables_extension_only_capabilities(self) -> None:
        profile = get_experiment_profile("B0_H")
        self.assertTrue(profile.use_correction)
        self.assertTrue(profile.use_structured_output)
        self.assertFalse(profile.use_runtime_state_annotation_filtering)
        self.assertFalse(profile.allow_menu_grounding)
        self.assertFalse(profile.allow_subgoal_memory)
        self.assertFalse(profile.allow_fallback_reclick)
        self.assertFalse(profile.allow_heuristic_verifier)

    def test_static_annotation_selection_is_state_free(self) -> None:
        annotation_list = [
            {"interactivity": True, "type": "text"},
            {"interactivity": True, "type": "icon"},
            {"interactivity": False, "type": "text"},
            {"interactivity": True, "type": "icon"},
        ]

        selected = select_annotation_indices(annotation_list, runtime_state=None)

        self.assertEqual(selected, [0, 1, 3])

    def test_e1_uses_b0_h_step_synth_profile(self) -> None:
        self.assertEqual(resolve_step_synth_profile_name("E1"), "B0_H")

    def test_e2_capability_provenance_marks_command_overlay(self) -> None:
        provenance = build_capability_provenance(
            "E2",
            entrypoint="run_baseline.py",
            comparable_entrypoint=True,
        )
        self.assertTrue(provenance["command_overlay_enabled"])
        self.assertTrue(provenance["comparable_entrypoint"])


if __name__ == "__main__":
    unittest.main()
