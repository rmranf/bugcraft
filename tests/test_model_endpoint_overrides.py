import importlib
import os
import unittest


class ModelEndpointOverrideTest(unittest.TestCase):
    def setUp(self) -> None:
        self.keys = [
            "ACTION_MODEL_PROVIDER",
            "ACTION_MODEL_NAME",
            "ACTION_MODEL_BASE_URL",
            "ACTION_MODEL_API_KEY",
            "STEP_SYNTH_MODEL_NAME",
            "STEP_SYNTH_BASE_URL",
            "STEP_SYNTH_API_KEY",
            "STEP_SYNTH_REQUEST_TIMEOUT_SEC",
            "ACTION_MODEL_REQUEST_TIMEOUT_SEC",
            "BUGCRAFT_REMOTE_VLLM_ENDPOINT",
            "BUGCRAFT_REMOTE_VLLM_MODEL",
            "BUGCRAFT_REMOTE_VLLM_API_KEY",
        ]
        self.original_env = {key: os.environ.get(key) for key in self.keys}

    def tearDown(self) -> None:
        for key, value in self.original_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value

    def test_action_model_override_wins_over_shared_remote(self) -> None:
        os.environ["ACTION_MODEL_PROVIDER"] = "local_vllm"
        os.environ["BUGCRAFT_REMOTE_VLLM_ENDPOINT"] = "http://shared.example/v1"
        os.environ["BUGCRAFT_REMOTE_VLLM_MODEL"] = "shared-model"
        os.environ["ACTION_MODEL_BASE_URL"] = "http://adapter.example/v1"
        os.environ["ACTION_MODEL_NAME"] = "phase2-adapter"
        os.environ["ACTION_MODEL_API_KEY"] = "adapter-key"

        env = importlib.import_module("action_model.environment")
        env = importlib.reload(env)

        self.assertEqual(env.BASE_URL, "http://adapter.example/v1")
        self.assertEqual(env.MODEL_NAME, "phase2-adapter")
        self.assertEqual(env.API_KEY, "adapter-key")

    def test_step_synth_override_wins_over_shared_remote(self) -> None:
        os.environ["BUGCRAFT_REMOTE_VLLM_ENDPOINT"] = "http://shared.example/v1"
        os.environ["BUGCRAFT_REMOTE_VLLM_MODEL"] = "shared-model"
        os.environ["STEP_SYNTH_BASE_URL"] = "http://steps.example/v1"
        os.environ["STEP_SYNTH_MODEL_NAME"] = "base-steps-model"
        os.environ["STEP_SYNTH_API_KEY"] = "steps-key"

        env = importlib.import_module("step_synth.environment")
        env = importlib.reload(env)

        self.assertEqual(env.STEP_SYNTH_BASE_URL, "http://steps.example/v1")
        self.assertEqual(env.MODEL_NAME, "base-steps-model")
        self.assertEqual(env.STEP_SYNTH_API_KEY, "steps-key")

    def test_timeout_overrides_win_over_config_default(self) -> None:
        os.environ["ACTION_MODEL_PROVIDER"] = "local_vllm"
        os.environ["ACTION_MODEL_REQUEST_TIMEOUT_SEC"] = "120"
        os.environ["STEP_SYNTH_REQUEST_TIMEOUT_SEC"] = "90"

        action_env = importlib.import_module("action_model.environment")
        action_env = importlib.reload(action_env)
        step_env = importlib.import_module("step_synth.environment")
        step_env = importlib.reload(step_env)

        self.assertEqual(action_env.ACTION_MODEL_REQUEST_TIMEOUT_SEC, 120.0)
        self.assertEqual(step_env.STEP_SYNTH_REQUEST_TIMEOUT_SEC, 90.0)


if __name__ == "__main__":
    unittest.main()
