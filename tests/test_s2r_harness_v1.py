import unittest

from experiments.ours_lite.s2r_harness_v1 import apply_s2r_harness_v1
from experiments.ours_lite.schemas import BugContext


def _make_context(*, steps, title="Test bug", description="Test description", bug_report_text=None):
    bug_report = (
        bug_report_text
        if bug_report_text is not None
        else f"Version: 19w39a\nTitle: {title}\nDescription: {description}"
    )
    return BugContext(
        bug_id="MC-TEST",
        issue_json_path="C:/bugcraft/bugcraft/bug_reports/MC-TEST/issue.json",
        issue_name="MC-TEST",
        version="19w39a",
        release_version="19w39a",
        title=title,
        description=description,
        bug_report_text=bug_report,
        comments=[],
        attachments=[],
        worlds=[],
        datapacks=[],
        steps=steps,
    )


class S2RHarnessV1Tests(unittest.TestCase):
    def test_schema_validator_repairs_missing_title_and_drops_empty_steps(self) -> None:
        raw_context = _make_context(
            steps=[
                {
                    "title": "",
                    "steps": ["  ", "Use the command /gamemode creative"],
                }
            ]
        )
        bug_context = _make_context(
            steps=[
                {
                    "title": "",
                    "steps": ["", "Use the command /gamemode creative"],
                }
            ]
        )

        updated_context, report = apply_s2r_harness_v1(raw_context, bug_context)

        self.assertEqual(report.overall_status, "tagged")
        self.assertFalse(report.reject_execution)
        self.assertEqual(updated_context.steps[0]["title"], "Cluster 1")
        self.assertEqual(updated_context.steps[0]["steps"], ["Use the command /gamemode creative"])
        self.assertIn("cluster_title_missing", report.warning_codes)
        self.assertIn("empty_step_dropped", report.warning_codes)

    def test_environment_spec_completion_infers_flat_creative_cheats_and_rules(self) -> None:
        raw_context = _make_context(
            steps=[
                {
                    "title": "Setup",
                    "steps": [
                        "Create a new flat world with cheats enabled.",
                        "Use the command /gamemode creative.",
                        "Use the command /gamerule doDaylightCycle false.",
                    ],
                }
            ]
        )
        bug_context = _make_context(steps=list(raw_context.steps))

        updated_context, report = apply_s2r_harness_v1(raw_context, bug_context)
        spec = updated_context.s2r_environment_spec

        self.assertEqual(spec["world_type"], "flat")
        self.assertEqual(spec["game_mode"], "creative")
        self.assertEqual(spec["cheats"], "on")
        self.assertEqual(spec["required_rules"]["doDaylightCycle"], "false")
        self.assertEqual(report.environment_spec["world_type"], "flat")

    def test_environment_spec_completion_infers_menu_style_settings_and_superflat_preset(self) -> None:
        raw_context = _make_context(
            steps=[
                {
                    "title": "Configure World Settings",
                    "steps": [
                        "Ensure the 'Allow Cheats' option is set to 'ON'.",
                        "In the 'Game Mode' dropdown, select 'Creative'.",
                        "In the 'World Type' dropdown menu, select 'Superflat'.",
                        "In the 'Superflat Presets' dropdown menu, select 'Tunneler's Dream'.",
                    ],
                }
            ]
        )
        bug_context = _make_context(steps=list(raw_context.steps))

        updated_context, report = apply_s2r_harness_v1(raw_context, bug_context)
        spec = updated_context.s2r_environment_spec

        self.assertEqual(spec["cheats"], "on")
        self.assertEqual(spec["game_mode"], "creative")
        self.assertEqual(spec["world_type"], "superflat")
        self.assertEqual(spec["world_preset"], "tunneler's dream")
        self.assertEqual(report.overall_status, "pass")

    def test_superflat_alias_does_not_conflict_with_flatworld_parenthetical(self) -> None:
        raw_context = _make_context(
            steps=[
                {
                    "title": "World Setup",
                    "steps": [
                        "Create a new world with World Type set to 'Superflat' (Flatworld).",
                    ],
                }
            ]
        )
        bug_context = _make_context(steps=list(raw_context.steps))

        updated_context, report = apply_s2r_harness_v1(raw_context, bug_context)

        self.assertEqual(updated_context.s2r_environment_spec["world_type"], "superflat")
        self.assertNotIn("conflicting_world_type_signals", report.warning_codes)

    def test_environment_spec_prefers_world_setup_game_mode_over_runtime_switch(self) -> None:
        raw_context = _make_context(
            steps=[
                {
                    "title": "World Setup",
                    "steps": [
                        "In the 'Create New World' screen, ensure 'Allow Cheats' is set to 'ON'.",
                        "In the 'World Type' dropdown, select 'Flat'.",
                        "In the 'Game Mode' dropdown, select 'Creative'.",
                    ],
                },
                {
                    "title": "Preparation Commands",
                    "steps": [
                        "Type the command '/gamemode survival' and press Enter to switch from Creative to Survival mode.",
                    ],
                },
            ]
        )
        bug_context = _make_context(steps=list(raw_context.steps))

        updated_context, report = apply_s2r_harness_v1(raw_context, bug_context)

        self.assertEqual(updated_context.s2r_environment_spec["game_mode"], "creative")
        self.assertNotIn("conflicting_game_mode_signals", report.warning_codes)
        self.assertNotIn("environment_spec_missing_game_mode", report.warning_codes)

    def test_environment_spec_prefers_initial_survival_setup_over_later_spectator_switch(self) -> None:
        raw_context = _make_context(
            steps=[
                {
                    "title": "World Setup and Entry",
                    "steps": [
                        "Create a new world with World Type set to 'Flat', Game Mode set to 'Survival', and ensure 'Allow Cheats' is set to 'ON'.",
                    ],
                },
                {
                    "title": "Spectator Mode Configuration",
                    "steps": [
                        "Execute the command '/gamemode spectator' to switch to spectator mode.",
                    ],
                },
            ]
        )
        bug_context = _make_context(steps=list(raw_context.steps))

        updated_context, report = apply_s2r_harness_v1(raw_context, bug_context)

        self.assertEqual(updated_context.s2r_environment_spec["game_mode"], "survival")
        self.assertNotIn("conflicting_game_mode_signals", report.warning_codes)
        self.assertNotIn("environment_spec_missing_game_mode", report.warning_codes)

    def test_environment_spec_defaults_to_survival_for_new_world_when_game_mode_unspecified(self) -> None:
        raw_context = _make_context(
            steps=[
                {
                    "title": "Launch and Navigate to World Creation",
                    "steps": [
                        "Click the 'Create New World' button to open the world creation menu.",
                    ],
                },
                {
                    "title": "Configure World Settings",
                    "steps": [
                        "Ensure the 'Allow Cheats' option is set to 'ON'.",
                        "In the 'World Type' dropdown menu, select 'Superflat'.",
                    ],
                },
            ]
        )
        bug_context = _make_context(steps=list(raw_context.steps))

        updated_context, report = apply_s2r_harness_v1(raw_context, bug_context)

        self.assertEqual(updated_context.s2r_environment_spec["game_mode"], "survival")
        self.assertNotIn("environment_spec_missing_game_mode", report.warning_codes)

    def test_missing_explicit_cheats_step_is_inserted_for_command_heavy_world_setup(self) -> None:
        raw_context = _make_context(
            steps=[
                {
                    "title": "World Setup",
                    "steps": [
                        "Click 'Create New World' to start the world creation process.",
                        "In the 'Game Mode' dropdown, select 'Creative' to ensure cheats are enabled and simplify reproduction.",
                        "In the 'World Type' dropdown, select 'Flat' to create a predictable environment.",
                        "Click 'Create World' to generate the new world.",
                    ],
                },
                {
                    "title": "Preparation",
                    "steps": [
                        "Use the command '/summon villager ~ ~1 ~' to spawn a villager.",
                    ],
                },
            ]
        )
        bug_context = _make_context(steps=list(raw_context.steps))

        updated_context, report = apply_s2r_harness_v1(raw_context, bug_context)

        self.assertEqual(report.overall_status, "pass")
        self.assertFalse(report.reject_execution)
        self.assertNotIn("cheats_required_not_explicit_in_plan", report.warning_codes)
        self.assertIn(
            "Ensure the 'Allow Cheats' option is set to 'ON' so the later command steps can execute.",
            updated_context.steps[0]["steps"],
        )
        self.assertEqual(report.final_step_count, 6)
        self.assertIn("inserted_explicit_cheats_step", ",".join(report.repairs))

    def test_command_sanity_flags_missing_slash_and_unverified_root(self) -> None:
        raw_context = _make_context(
            steps=[
                {
                    "title": "Commands",
                    "steps": [
                        "Use the command gamemode creative.",
                        "Use the command /world select Testing.zip.",
                    ],
                }
            ]
        )
        bug_context = _make_context(steps=list(raw_context.steps))

        _, report = apply_s2r_harness_v1(raw_context, bug_context)
        findings = report.command_findings

        missing_slash = next(
            item for item in findings if item["canonical_command"] == "/gamemode creative"
        )
        unverified_root = next(
            item for item in findings if item["canonical_command"] == "/world select Testing.zip"
        )

        self.assertIn("missing_slash_prefix", missing_slash["issue_codes"])
        self.assertIn("unverified_command_root", unverified_root["issue_codes"])

    def test_command_extraction_trims_trailing_narration_after_quoted_commands(self) -> None:
        raw_context = _make_context(
            steps=[
                {
                    "title": "Narrated Commands",
                    "steps": [
                        "Type '/save-all' and press Enter.",
                        "Type '/reloadchunks' if available in the current version.",
                    ],
                }
            ]
        )
        bug_context = _make_context(steps=list(raw_context.steps))

        _, report = apply_s2r_harness_v1(raw_context, bug_context)
        canonical_commands = {item["canonical_command"] for item in report.command_findings}

        self.assertIn("/save-all", canonical_commands)
        self.assertIn("/reloadchunks", canonical_commands)
        self.assertNotIn("/save-all' and press Enter", canonical_commands)

    def test_command_extraction_ignores_inline_slash_words_that_are_not_commands(self) -> None:
        raw_context = _make_context(
            steps=[
                {
                    "title": "Verify Default Superflat Layers",
                    "steps": [
                        "In the layer editor, ensure the default layers are present and do not modify them or add/remove any layers.",
                    ],
                }
            ]
        )
        bug_context = _make_context(steps=list(raw_context.steps))

        _, report = apply_s2r_harness_v1(raw_context, bug_context)

        self.assertEqual(report.command_findings, [])

    def test_command_extraction_trims_parenthetical_narration_after_quoted_command(self) -> None:
        raw_context = _make_context(
            steps=[
                {
                    "title": "Spectator Mode Configuration",
                    "steps": [
                        "Move the spawn point using '/spawnpoint ~ ~100 ~' (assuming the death was at 0,0,0) or simply note that the default flat world spawn is at the center.",
                    ],
                }
            ]
        )
        bug_context = _make_context(steps=list(raw_context.steps))

        _, report = apply_s2r_harness_v1(raw_context, bug_context)
        canonical_commands = {item["canonical_command"] for item in report.command_findings}

        self.assertIn("/spawnpoint ~ ~100 ~", canonical_commands)
        self.assertNotIn(
            "/spawnpoint ~ ~100 ~' (assuming the death was at 0,0,0) or simply note that the default flat world spawn is at the center",
            canonical_commands,
        )

    def test_optional_unverified_command_reference_does_not_tag_report(self) -> None:
        raw_context = _make_context(
            steps=[
                {
                    "title": "Functionality Verification",
                    "steps": [
                        "Attempt to reload chunks by pressing 'F3' followed by 'A' (or typing '/reloadchunks' if available in the specific snapshot context) to verify behavior.",
                    ],
                }
            ]
        )
        bug_context = _make_context(steps=list(raw_context.steps))

        _, report = apply_s2r_harness_v1(raw_context, bug_context)
        finding = next(item for item in report.command_findings if item["canonical_command"] == "/reloadchunks")

        self.assertEqual(finding["status"], "PASS")
        self.assertIn("optional_unverified_command_root", finding["issue_codes"])
        self.assertNotIn("unverified_command_root", report.warning_codes)

    def test_hyphenated_command_root_uses_base_wiki_alias_for_verification(self) -> None:
        raw_context = _make_context(
            steps=[
                {
                    "title": "Save Verification",
                    "steps": [
                        "Attempt to save the world using '/save-all' to verify the save operation.",
                    ],
                }
            ]
        )
        bug_context = _make_context(steps=list(raw_context.steps))

        _, report = apply_s2r_harness_v1(raw_context, bug_context)
        finding = next(item for item in report.command_findings if item["canonical_command"] == "/save-all")

        self.assertEqual(finding["status"], "PASS")
        self.assertTrue(finding["wiki_reference_found"])
        self.assertNotIn("unverified_command_root", finding["issue_codes"])

    def test_exact_unverified_command_reference_does_not_tag_report(self) -> None:
        raw_context = _make_context(
            steps=[
                {
                    "title": "Execute Command and Observe Crash",
                    "steps": [
                        "Type the following command exactly as written and press Enter: /keybind minecraft:up minecraft:forward",
                    ],
                }
            ]
        )
        bug_context = _make_context(steps=list(raw_context.steps))

        _, report = apply_s2r_harness_v1(raw_context, bug_context)
        finding = next(
            item
            for item in report.command_findings
            if item["canonical_command"] == "/keybind minecraft:up minecraft:forward"
        )

        self.assertEqual(finding["status"], "PASS")
        self.assertIn("explicit_unverified_command_root", finding["issue_codes"])
        self.assertNotIn("unverified_command_root", report.warning_codes)

    def test_ui_only_keybind_bug_rewrites_world_shortcut_plan_to_controls_menu(self) -> None:
        bug_report_text = (
            "Version: 23w03a\n"
            "Title: The game crashes when navigating with arrow keys after changing key binds\n"
            "Steps to Reproduce:\n"
            "1. Go to Settings > Controls > Key Binds\n"
            "2. Mouse over a key bind and Left click to change it.\n"
            "3. Select a new or the same key on the keyboard.\n"
            "4. Without changing the focus with the mouse to a different keybind, press the Up or Down arrow.\n"
        )
        raw_context = _make_context(
            bug_report_text=bug_report_text,
            steps=[
                {
                    "title": "Launch and Access World Creation",
                    "steps": [
                        "Launch Minecraft Java Edition and wait for the main menu to load.",
                        "Click the 'Singleplayer' button to access the world selection screen.",
                        "Click the 'Create New World' button to start the world creation process.",
                    ],
                },
                {
                    "title": "Execute Command and Observe Crash",
                    "steps": [
                        "Type the following command exactly as written and press Enter: /keybind minecraft:up minecraft:forward",
                    ],
                },
            ],
        )
        bug_context = _make_context(bug_report_text=bug_report_text, steps=list(raw_context.steps))

        updated_context, report = apply_s2r_harness_v1(raw_context, bug_context)
        plan_text = "\n".join(
            step_text
            for cluster in updated_context.steps
            for step_text in cluster["steps"]
        )

        self.assertIn("Controls...", plan_text)
        self.assertIn("Key Binds...", plan_text)
        self.assertIn("Up Arrow", plan_text)
        self.assertNotIn("Create New World", plan_text)
        self.assertEqual(report.command_findings, [])
        self.assertIn("ui_only_path_repaired", report.warning_codes)
        self.assertNotIn("environment_spec_missing_world_type", report.warning_codes)

    def test_default_superflat_bug_rewrites_custom_invalid_biome_recipe(self) -> None:
        bug_report_text = (
            "Version: 1.16.2-pre2\n"
            "Title: Game crashes/freezes after creating/entering a Superflat world without presets\n"
            "Description: When create a superflat world without presets, it crashes.\n"
        )
        raw_context = _make_context(
            bug_report_text=bug_report_text,
            steps=[
                {
                    "title": "Configure World Settings",
                    "steps": [
                        "Ensure the 'Allow Cheats' option is set to 'ON'.",
                        "In the 'World Type' dropdown menu, select 'Superflat'.",
                    ],
                },
                {
                    "title": "Customize Superflat Layers",
                    "steps": [
                        "In the 'Superflat Presets' section, click the 'Customize' button to open the layer editor.",
                        "In the layer editor, add a custom layer containing an unregistered or invalid biome and click 'Done' to save the preset.",
                    ],
                },
            ],
        )
        bug_context = _make_context(bug_report_text=bug_report_text, steps=list(raw_context.steps))

        updated_context, report = apply_s2r_harness_v1(raw_context, bug_context)
        plan_text = "\n".join(
            step_text
            for cluster in updated_context.steps
            for step_text in cluster["steps"]
        )

        self.assertIn("Do not open the customization editor", plan_text)
        self.assertNotIn("invalid biome", plan_text)
        self.assertNotIn("Allow Cheats", plan_text)
        self.assertIn("default_settings_semantics_repaired", report.warning_codes)

    def test_default_superflat_bug_rewrites_unnecessary_game_mode_override(self) -> None:
        bug_report_text = (
            "Version: 20w21a\n"
            "Title: Some Superflat presets crash immediately when trying to generate them\n"
            "Description: All other options in the Create New World menu were default except for gamemode, "
            "which I first tried with Creative and then with Survival, and got the same result.\n"
        )
        raw_context = _make_context(
            bug_report_text=bug_report_text,
            steps=[
                {
                    "title": "Create New World",
                    "steps": [
                        "Ensure the 'Game Mode' is set to 'Creative'.",
                        "In the 'World Type' dropdown menu, select 'Superflat'.",
                    ],
                }
            ],
        )
        bug_context = _make_context(bug_report_text=bug_report_text, steps=list(raw_context.steps))

        updated_context, report = apply_s2r_harness_v1(raw_context, bug_context)

        self.assertIn("default values", updated_context.steps[0]["steps"][0])
        self.assertNotIn("Creative", updated_context.steps[0]["steps"][0])
        self.assertIn("default_settings_semantics_repaired", report.warning_codes)

    def test_superflat_bug_rewrites_invented_customization_when_report_does_not_mention_it(self) -> None:
        bug_report_text = (
            "Version: 1.16.2-pre2\n"
            "Title: Game crashes after creating/entering a Superflat world\n"
            "Description: When create a superflat world, it crash.\n"
        )
        raw_context = _make_context(
            bug_report_text=bug_report_text,
            steps=[
                {
                    "title": "Customize Superflat Layers",
                    "steps": [
                        "In the 'Superflat Presets' section, click the 'Customize' button to open the layer editor.",
                        "In the layer editor, add a custom layer containing an unregistered or invalid biome and click 'Done' to save the preset.",
                    ],
                }
            ],
        )
        bug_context = _make_context(bug_report_text=bug_report_text, steps=list(raw_context.steps))

        updated_context, report = apply_s2r_harness_v1(raw_context, bug_context)
        plan_text = "\n".join(
            step_text
            for cluster in updated_context.steps
            for step_text in cluster["steps"]
        )

        self.assertIn("Do not open the customization editor", plan_text)
        self.assertIn("invented_superflat_customization_repaired", report.warning_codes)

    def test_semantic_command_repair_rewrites_invalid_entity_setblock_in_steps(self) -> None:
        raw_context = _make_context(
            steps=[
                {
                    "title": "Bee Spawning",
                    "steps": [
                        "Use the command '/summon bee ~ ~1 ~' to spawn a bee entity.",
                        "Move forward and use the command '/setblock ~ ~1 ~1 minecraft:bee' to spawn a second bee directly in front of the player.",
                    ],
                }
            ]
        )
        bug_context = _make_context(steps=list(raw_context.steps))

        updated_context, report = apply_s2r_harness_v1(raw_context, bug_context)

        self.assertIn("/summon bee ~ ~1 ~1", updated_context.steps[0]["steps"][1])
        self.assertNotIn("/setblock ~ ~1 ~1 minecraft:bee", updated_context.steps[0]["steps"][1])
        self.assertIn("semantic_command_repaired", report.warning_codes)
        canonical_commands = {item["canonical_command"] for item in report.command_findings}
        self.assertIn("/summon bee ~ ~1 ~1", canonical_commands)
        self.assertNotIn("/setblock ~ ~1 ~1 minecraft:bee", canonical_commands)

    def test_bug_report_order_repair_moves_inventory_after_bee_sting(self) -> None:
        raw_context = _make_context(
            bug_report_text=(
                "Version: 19w39a\n"
                "Title: Viewing 'potion' effect from bee sting crashes game\n"
                "Description: Steps to reproduce:\n"
                "1: Get stung by a bee\n"
                "2: Open your inventory"
            ),
            steps=[
                {
                    "title": "Crash Reproduction",
                    "steps": [
                        "Interact with the bee by pressing the 'E' key to open the inventory screen, which should trigger the bee sting and display the 'potion' effect.",
                        "While the inventory is open, look directly at the 'potion' effect icon in the inventory to reproduce the crash.",
                    ],
                }
            ]
        )
        bug_context = _make_context(steps=list(raw_context.steps))

        updated_context, report = apply_s2r_harness_v1(raw_context, bug_context)

        repaired_step = updated_context.steps[0]["steps"][0]
        self.assertIn("Get stung by the bee first", repaired_step)
        self.assertIn("open the inventory", repaired_step)
        self.assertIn("step_order_repaired", report.warning_codes)

    def test_bee_sting_inventory_bug_rewrites_creative_step_to_survival_first(self) -> None:
        raw_context = _make_context(
            title="Viewing 'potion' effect from bee sting crashes game",
            bug_report_text=(
                "Version: 19w39a\n"
                "Title: Viewing 'potion' effect from bee sting crashes game\n"
                "Description: Steps to reproduce:\n"
                "1: Get stung by a bee\n"
                "2: Open your inventory"
            ),
            steps=[
                {
                    "title": "Mode Configuration",
                    "steps": [
                        "Enter the game world and switch to Creative mode using the command '/gamemode creative' to allow easy movement and interaction without survival mechanics interfering.",
                    ],
                }
            ],
        )
        bug_context = _make_context(
            title=raw_context.title,
            bug_report_text=raw_context.bug_report_text,
            steps=list(raw_context.steps),
        )

        updated_context, report = apply_s2r_harness_v1(raw_context, bug_context)

        repaired_step = updated_context.steps[0]["steps"][0]
        self.assertIn("Stay in Survival mode", repaired_step)
        self.assertNotIn("/gamemode creative", repaired_step)
        self.assertNotIn("/effect check", {item["canonical_command"] for item in report.command_findings})
        self.assertIn("survival_first_mode_repaired", report.warning_codes)
        self.assertEqual(updated_context.s2r_environment_spec["game_mode"], "survival")

    def test_empty_plan_is_rejected_after_schema_cleanup(self) -> None:
        raw_context = _make_context(
            steps=[
                {"title": "", "steps": ["", "   "]},
            ]
        )
        bug_context = _make_context(steps=list(raw_context.steps))

        _, report = apply_s2r_harness_v1(raw_context, bug_context)

        self.assertTrue(report.reject_execution)
        self.assertEqual(report.overall_status, "reject")
        self.assertEqual(report.failure_info["failure_code"], "invalid_step_plan")


if __name__ == "__main__":
    unittest.main()
