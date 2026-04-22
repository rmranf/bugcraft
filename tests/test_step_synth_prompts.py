import unittest

from step_synth.prompts import (
    build_alternate_soln_prompt,
    build_initial_s2r_prompt,
)


class StepSynthPromptPolicyTest(unittest.TestCase):
    def test_baseline_prompt_disallows_setup_shortcuts(self) -> None:
        prompt = build_initial_s2r_prompt(False)
        self.assertIn("Do not introduce new setup shortcut commands", prompt)

    def test_e2_prompt_allows_setup_shortcuts(self) -> None:
        prompt = build_initial_s2r_prompt(True)
        self.assertIn("You may introduce setup shortcut commands", prompt)

    def test_alternate_solution_prompt_inherits_overlay_policy(self) -> None:
        prompt = build_alternate_soln_prompt(False)
        self.assertIn("Report-faithful commands are allowed", prompt)


if __name__ == "__main__":
    unittest.main()
