import unittest

from action_model import policy_extension


class PolicyExtensionCommandAlignmentTest(unittest.TestCase):
    def test_extract_declared_commands_strips_trailing_in_the_chat_prose(self) -> None:
        commands = policy_extension._extract_declared_commands(
            "Execute the command '/tp @s @e[type=minecraft:ender_dragon,limit=1]' in the chat."
        )

        self.assertEqual(commands, ["/tp @s @e[type=minecraft:ender_dragon,limit=1]"])

    def test_extract_declared_commands_preserves_execute_dimension_token(self) -> None:
        commands = policy_extension._extract_declared_commands(
            "Run '/execute in minecraft:overworld run tp @s 0 80 0' to move the player."
        )

        self.assertEqual(commands, ["/execute in minecraft:overworld run tp @s 0 80 0"])

    def test_reflection_indicates_sting_event_respects_negative_context(self) -> None:
        self.assertFalse(
            policy_extension.reflection_indicates_sting_event(
                "The player has not been stung yet, and the inventory is not open."
            )
        )
        self.assertFalse(
            policy_extension.reflection_indicates_sting_event(
                "There is no visible sting effect, and no bee-sting-like effect icon is present."
            )
        )
        self.assertTrue(
            policy_extension.reflection_indicates_sting_event(
                "The player was stung by the bee and the post sting effect is visible."
            )
        )

    def test_align_actions_rewrites_drift_to_next_missing_declared_command(self) -> None:
        current_cluster = {
            "title": "Bee Spawning",
            "steps": [
                "Use the command '/summon bee ~ ~1 ~' to spawn a bee entity.",
                "Move the player forward until they are close to the bee, then use the command '/setblock ~ ~1 ~1 minecraft:bee' to spawn a second bee directly in front of the player.",
            ],
        }
        working_trajectory = [
            {
                "current_title": "Bee Spawning",
                "action": ['command("/summon bee ~ ~1 ~")'],
            }
        ]

        actions, note = policy_extension.align_actions_with_step_commands(
            ['command("/tp @p ~ ~ ~3")'],
            current_cluster,
            working_trajectory,
        )

        self.assertEqual(actions, ['command("/summon bee ~ ~1 ~1")'])
        self.assertIn("/summon bee ~ ~1 ~1", note)

    def test_align_actions_keeps_next_missing_declared_command(self) -> None:
        current_cluster = {
            "title": "Bee Spawning",
            "steps": [
                "Use the command '/summon bee ~ ~1 ~' to spawn a bee entity.",
                "Then use the command '/setblock ~ ~1 ~1 minecraft:bee' to spawn a second bee.",
            ],
        }
        working_trajectory = [
            {
                "current_title": "Bee Spawning",
                "action": ['command("/summon bee ~ ~1 ~")'],
            }
        ]

        actions, note = policy_extension.align_actions_with_step_commands(
            ['command("/summon bee ~ ~1 ~1")'],
            current_cluster,
            working_trajectory,
        )

        self.assertEqual(actions, ['command("/summon bee ~ ~1 ~1")'])
        self.assertEqual(note, "")

    def test_align_actions_uses_clean_declared_command_without_chat_suffix(self) -> None:
        current_cluster = {
            "title": "Dragon Spawning",
            "steps": [
                "Execute the command '/summon ender_dragon ~ ~10 ~' in the chat.",
                "Then execute the command '/tp @s @e[type=minecraft:ender_dragon,limit=1]' in the chat.",
            ],
        }
        working_trajectory = [
            {
                "current_title": "Dragon Spawning",
                "action": ['command("/summon ender_dragon ~ ~10 ~")'],
            }
        ]

        actions, note = policy_extension.align_actions_with_step_commands(
            ['command("/tp @s ~ ~ ~1")'],
            current_cluster,
            working_trajectory,
        )

        self.assertEqual(
            actions,
            ['command("/tp @s @e[type=minecraft:ender_dragon,limit=1]")'],
        )
        self.assertNotIn("in the chat", note)

    def test_build_step_context_lists_exact_commands(self) -> None:
        bug_steps = [
            {
                "title": "Bee Spawning",
                "steps": [
                    "Use the command '/summon bee ~ ~1 ~' to spawn a bee entity.",
                    "Then use the command '/setblock ~ ~1 ~1 minecraft:bee' to spawn a second bee.",
                ],
            }
        ]

        context, subgoal_kind = policy_extension.build_step_context(bug_steps, 0, [])

        self.assertEqual(subgoal_kind, "bee_setup")
        self.assertIn("Exact Commands In Current Cluster:", context)
        self.assertIn("/summon bee ~ ~1 ~", context)
        self.assertIn("/summon bee ~ ~1 ~1", context)
        self.assertNotIn("/setblock ~ ~1 ~1 minecraft:bee", context)

    def test_cluster_declared_command_completion_marks_all_successful_commands_complete(self) -> None:
        current_cluster = {
            "title": "Bee Spawning",
            "steps": [
                "Use the command '/summon bee ~ ~1 ~' to spawn a bee entity.",
                "Then use the command '/setblock ~ ~1 ~1 minecraft:bee' to spawn a second bee.",
            ],
        }
        working_trajectory = [
            {
                "current_title": "Bee Spawning",
                "action": ['command("/summon bee ~ ~1 ~")'],
                "reflection": {"classification": "SUCCESS"},
            },
            {
                "current_title": "Bee Spawning",
                "action": ['command("/summon bee ~ ~1 ~1")'],
                "reflection": {"classification": "MOVE_TO_NEXT_CLUSTER"},
            },
        ]

        completion = policy_extension.evaluate_cluster_declared_command_completion(
            current_cluster,
            working_trajectory,
        )

        self.assertTrue(completion["completed"])
        self.assertEqual(completion["missing_commands"], [])
        self.assertIn("/summon bee ~ ~1 ~1", completion["executed_commands"])

    def test_build_step_context_adds_sting_rule_when_inventory_follows_sting(self) -> None:
        bug_steps = [
            {
                "title": "Crash Reproduction",
                "steps": [
                    "Get stung by the bee first, then press the 'E' key to open the inventory screen and view the active potion effect.",
                    "While the inventory is open, look directly at the potion effect icon in the inventory to reproduce the crash.",
                ],
            }
        ]

        context, subgoal_kind = policy_extension.build_step_context(bug_steps, 0, [])

        self.assertEqual(subgoal_kind, "sting")
        self.assertIn("Sting Rule: Do not open the inventory before the bee sting has already happened.", context)
        self.assertIn("Movement Rule: Avoid large vertical teleports", context)

    def test_sting_subgoal_rewrites_execute_command_to_safe_tp_before_sting(self) -> None:
        current_cluster = {
            "title": "Crash Reproduction",
            "steps": [
                "Get stung by the bee first, then press the 'E' key to open the inventory screen and view the active potion effect.",
            ],
        }

        actions, note = policy_extension.align_actions_with_subgoal_constraints(
            ['command("/execute as @p at @s run ~ ~ ~1 ~")', 'wait(2)'],
            current_cluster,
            "sting",
            [],
        )

        self.assertEqual(actions, ['command("/tp @p ~ ~0 ~1")', 'wait(2)'])
        self.assertIn("rewrote_unsafe_sting_command", note)

    def test_sting_subgoal_inserts_left_click_before_wait_after_positioning(self) -> None:
        current_cluster = {
            "title": "Crash Reproduction",
            "steps": [
                "Get stung by the bee first, then press the 'E' key to open the inventory screen and view the active potion effect.",
            ],
        }
        working_trajectory = [
            {
                "current_title": "Crash Reproduction",
                "action": ['command("/tp @p ~ ~0 ~3")'],
                "reflection": {"classification": "SUCCESS", "text": "The player moved closer to the bee."},
            }
        ]

        actions, note = policy_extension.align_actions_with_subgoal_constraints(
            ['wait(5)'],
            current_cluster,
            "sting",
            working_trajectory,
        )

        self.assertEqual(actions, ['press("left_click", 0.2)', 'wait(5)'])
        self.assertIn("inserted_left_click_to_provoke_bee_before_wait", note)

    def test_sting_subgoal_replaces_repeat_positioning_with_provocation(self) -> None:
        current_cluster = {
            "title": "Crash Reproduction",
            "steps": [
                "Get stung by the bee first, then press the 'E' key to open the inventory screen and view the active potion effect.",
            ],
        }
        working_trajectory = [
            {
                "current_title": "Crash Reproduction",
                "action": ['command("/tp @p ~ ~0 ~5")', 'wait(5)'],
                "reflection": {"classification": "SUCCESS", "text": "The player is closer to the bee."},
            }
        ]

        actions, note = policy_extension.align_actions_with_subgoal_constraints(
            ['command("/tp @p ~ ~0 ~5")'],
            current_cluster,
            "sting",
            working_trajectory,
        )

        self.assertEqual(actions, ['press("left_click", 0.2)', 'wait(3)'])
        self.assertIn("replaced_repeat_positioning_with_provocation", note)

    def test_sting_subgoal_does_not_treat_negative_sting_reflection_as_completed(self) -> None:
        current_cluster = {
            "title": "Crash Reproduction",
            "steps": [
                "Get stung by the bee first, then press the 'E' key to open the inventory screen and view the active potion effect.",
            ],
        }
        working_trajectory = [
            {
                "current_title": "Crash Reproduction",
                "action": ['command("/tp @p ~ ~0 ~1")'],
                "reflection": {
                    "classification": "SUCCESS",
                    "text": "However, the bee has not yet stung the player, and the inventory is not open.",
                },
            }
        ]

        actions, note = policy_extension.align_actions_with_subgoal_constraints(
            ['command("/tp @p ~ ~0 ~2")'],
            current_cluster,
            "sting",
            working_trajectory,
        )

        self.assertEqual(actions, ['press("left_click", 0.2)', 'wait(3)'])
        self.assertIn("replaced_repeat_positioning_with_provocation", note)

    def test_sting_subgoal_blocks_synthetic_effect_and_inventory_before_sting(self) -> None:
        current_cluster = {
            "title": "Crash Reproduction",
            "steps": [
                "Get stung by the bee first, then press the 'E' key to open the inventory screen and view the active potion effect.",
            ],
        }

        actions, note = policy_extension.align_actions_with_subgoal_constraints(
            ['click_place(2)', 'command("/effect give @p minecraft:bee_sting 10s")', 'press("e", 0.5)'],
            current_cluster,
            "sting",
            [],
        )

        self.assertEqual(actions, ['click_place(2)', 'press("left_click", 0.2)', 'wait(3)'])
        self.assertIn("blocked_synthetic_sting_effect_command", note)
        self.assertIn("blocked_inventory_before_sting", note)

    def test_sting_subgoal_rewrites_multi_bee_anger_command_to_single_target(self) -> None:
        current_cluster = {
            "title": "Crash Reproduction",
            "steps": [
                "Get stung by the bee first, then press the 'E' key to open the inventory screen and view the active potion effect.",
            ],
        }

        actions, note = policy_extension.align_actions_with_subgoal_constraints(
            ['command("/data merge entity @e[type=bee] {Anger:1}")'],
            current_cluster,
            "sting",
            [],
        )

        self.assertEqual(
            actions,
            ['command("/data merge entity @e[type=bee,sort=nearest,limit=1] {Anger:1000}")'],
        )
        self.assertIn("rewrote_multi_bee_anger_command", note)

    def test_sting_subgoal_escalates_repeat_wait_to_single_bee_anger_command(self) -> None:
        current_cluster = {
            "title": "Crash Reproduction",
            "steps": [
                "Get stung by the bee first, then press the 'E' key to open the inventory screen and view the active potion effect.",
            ],
        }
        working_trajectory = [
            {
                "current_title": "Crash Reproduction",
                "action": ['press("left_click", 0.2)', "wait(5)"],
                "reflection": {
                    "classification": "FAILURE",
                    "text": "The player has not been stung yet, and the inventory is not open.",
                },
            }
        ]

        actions, note = policy_extension.align_actions_with_subgoal_constraints(
            ["wait(5)"],
            current_cluster,
            "sting",
            working_trajectory,
        )

        self.assertEqual(
            actions,
            ['command("/tp @e[type=bee,sort=nearest,limit=1] @p")', 'press("left_click", 0.2)', 'command("/data merge entity @e[type=bee,sort=nearest,limit=1] {Anger:1000}")', "wait(3)"],
        )
        self.assertIn("forced_bee_pull_and_anger_after_failed_sting", note)

    def test_sting_subgoal_forces_bee_pull_after_failed_tp_retry(self) -> None:
        current_cluster = {
            "title": "Crash Reproduction",
            "steps": [
                "Get stung by the bee first, then press the 'E' key to open the inventory screen and view the active potion effect.",
            ],
        }
        working_trajectory = [
            {
                "current_title": "Crash Reproduction",
                "action": ['press("left_click", 0.2)', 'command("/data merge entity @e[type=bee,sort=nearest,limit=1] {Anger:1000}")', "wait(3)"],
                "reflection": {
                    "classification": "FAILURE",
                    "text": "The bee is not clearly visible in the immediate vicinity, and the player has not been stung yet.",
                },
            }
        ]

        actions, note = policy_extension.align_actions_with_subgoal_constraints(
            ['command("/tp @s ~ ~-5 ~")', "wait(3)"],
            current_cluster,
            "sting",
            working_trajectory,
        )

        self.assertEqual(
            actions,
            ['command("/tp @e[type=bee,sort=nearest,limit=1] @p")', 'press("left_click", 0.2)', 'command("/data merge entity @e[type=bee,sort=nearest,limit=1] {Anger:1000}")', "wait(3)"],
        )
        self.assertIn("forced_bee_pull_and_anger_after_failed_sting", note)


if __name__ == "__main__":
    unittest.main()
