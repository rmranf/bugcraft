import importlib
import os
import unittest
from unittest import mock


class StepSynthSchemaRepairTest(unittest.TestCase):
    def setUp(self) -> None:
        self.original_force = os.environ.get("STEP_SYNTH_FORCE_SCHEMA_REPAIR")

    def tearDown(self) -> None:
        if self.original_force is None:
            os.environ.pop("STEP_SYNTH_FORCE_SCHEMA_REPAIR", None)
        else:
            os.environ["STEP_SYNTH_FORCE_SCHEMA_REPAIR"] = self.original_force

    def _reload_step_synth_chains(self):
        step_env = importlib.import_module("step_synth.environment")
        importlib.reload(step_env)
        step_chains = importlib.import_module("step_synth.chains")
        return importlib.reload(step_chains)

    def test_parse_step_clusters_repairs_malformed_json_instance_when_forced(self) -> None:
        os.environ["STEP_SYNTH_FORCE_SCHEMA_REPAIR"] = "true"
        step_chains = self._reload_step_synth_chains()

        malformed = """
        {
          "step_clusters": [
            {
              "title": "Obtain Enchanted Mace",
              "steps": [
                "Type the command exactly as written: /give @p minecraft:mace[minecraft:enchantments={levels:{"minecraft:wind_burst":4}}]"
              ]
            }
          ]
        }
        """
        repaired = """
        {
          "step_clusters": [
            {
              "title": "Obtain Enchanted Mace",
              "steps": [
                "Type the command exactly as written: /give @p minecraft:mace[minecraft:enchantments={levels:{\\\"minecraft:wind_burst\\\":4}}]"
              ]
            }
          ]
        }
        """

        with mock.patch.object(step_chains, "_salvage_step_clusters_from_text", return_value=None):
            with mock.patch.object(step_chains, "_repair_schema_output", return_value=repaired) as repair_mock:
                parsed = step_chains._parse_step_clusters(malformed)

        self.assertEqual(parsed.step_clusters[0].title, "Obtain Enchanted Mace")
        self.assertIn("wind_burst", parsed.step_clusters[0].steps[0])
        repair_mock.assert_called_once()

    def test_parse_step_clusters_salvages_malformed_inner_quotes_without_model_repair(self) -> None:
        os.environ["STEP_SYNTH_FORCE_SCHEMA_REPAIR"] = "false"
        step_chains = self._reload_step_synth_chains()

        malformed = """
        {
          "step_clusters": [
            {
              "title": "Create New World",
              "steps": [
                "Launch Minecraft Java Edition and navigate to the 'Singleplayer' menu."
              ]
            },
            {
              "title": "Obtain Enchanted Mace",
              "steps": [
                "Open chat and type: /give @p minecraft:mace[minecraft:enchantments={levels:{"minecraft:wind_burst":4}}]",
                "Take the Mace from your inventory."
              ]
            }
          ]
        }
        """

        parsed = step_chains._parse_step_clusters(malformed)

        self.assertEqual(len(parsed.step_clusters), 2)
        self.assertEqual(parsed.step_clusters[1].title, "Obtain Enchanted Mace")
        self.assertIn("wind_burst", parsed.step_clusters[1].steps[0])
        self.assertEqual(parsed.step_clusters[1].steps[1], "Take the Mace from your inventory.")


if __name__ == "__main__":
    unittest.main()
