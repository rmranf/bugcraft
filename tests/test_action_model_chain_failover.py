import unittest

from action_model import chains


class ActionModelChainFailoverTests(unittest.TestCase):
    def tearDown(self):
        chains.reset_chain_endpoint()

    def test_reset_chain_endpoint_restores_primary_backend(self):
        manifest = chains.reset_chain_endpoint()
        self.assertEqual(manifest["active_backend_label"], "primary")
        self.assertTrue(str(manifest["active_base_url"]).strip())
        self.assertTrue(str(manifest["active_model_name"]).strip())

    def test_failover_to_local_ollama_switches_active_backend_when_available(self):
        chains.reset_chain_endpoint()
        if not chains.can_failover_to_local_ollama():
            self.skipTest("Local ollama endpoint is not configured as a distinct fallback backend.")
        manifest = chains.failover_to_local_ollama()
        self.assertIsNotNone(manifest)
        self.assertEqual(manifest["active_backend_label"], "local_ollama")
        self.assertEqual(
            str(manifest["active_base_url"]).rstrip("/"),
            str(manifest["local_base_url"]).rstrip("/"),
        )


if __name__ == "__main__":
    unittest.main()
