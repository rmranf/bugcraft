import os
from dotenv import load_dotenv
from experiments.common.endpoint_resolver import (
    normalize_config_path,
    resolve_numeric_setting,
    resolve_remote_vllm_endpoint,
)

load_dotenv()

def str_to_bool(value: str) -> bool:
    """Convert truthy strings to boolean"""
    return str(value).lower() in ("yes", "true", "t", "1", "y")

google_api_key = "WIP"
openai_base_url = "https://api.openai.com/v1"
google_api_base_url = "https://generativelanguage.googleapis.com/v1beta/openai/"
CONFIG_PATH = normalize_config_path()

ACTION_MODEL_PROVIDER = os.getenv("ACTION_MODEL_PROVIDER", "local_vllm")
if ACTION_MODEL_PROVIDER in {"local_vllm", "vllm", "openai_compatible"}:
    _remote_cfg = resolve_remote_vllm_endpoint(
        config_path=CONFIG_PATH,
        backend_label="action_model_shared",
    )
    MODEL_NAME = os.getenv("ACTION_MODEL_NAME", _remote_cfg.model_name)
    BASE_URL = os.getenv("ACTION_MODEL_BASE_URL", _remote_cfg.base_url).rstrip("/")
    API_KEY = os.getenv("ACTION_MODEL_API_KEY", _remote_cfg.api_key)
elif ACTION_MODEL_PROVIDER == "openai":
    MODEL_NAME = os.getenv("ACTION_MODEL_NAME")
    BASE_URL = openai_base_url
    API_KEY = os.getenv("OPENAI_API_KEY", "")
    #os.environ["OPENAI_API_KEY"] = openai_key
elif ACTION_MODEL_PROVIDER == "google":
    print("GoogleGenAI models are not supported at the moment.")
    MODEL_NAME = "gemini-2.0-flash-exp"
    BASE_URL = google_api_base_url
    API_KEY = google_api_key
    #os.environ["OPENAI_API_KEY"] = google_api_key

MAKE_FULLSCREEN = str_to_bool(os.getenv("MAKE_FULLSCREEN", "False"))
SEPERATE_THOUGHT = str_to_bool(os.getenv("SEPERATE_THOUGHT", "False"))
USE_CORRECTION = str_to_bool(os.getenv("USE_CORRECTION", "True"))
USE_UNANNOTATED_IMAGES = str_to_bool(os.getenv("USE_ANNOTATED_IMAGES", "False"))
USE_STRUCTURED_OUTPUT = str_to_bool(os.getenv("ACTION_MODEL_USE_STRUCTURED_OUTPUT", "True"))
STRUCTURED_OUTPUT_BACKEND = os.getenv("ACTION_MODEL_STRUCTURED_BACKEND", "xgrammar")
ACTION_MODEL_ENABLE_THINKING = str_to_bool(os.getenv("ACTION_MODEL_ENABLE_THINKING", "False"))
ENABLE_MENU_GROUNDING = str_to_bool(os.getenv("ACTION_MODEL_ENABLE_MENU_GROUNDING", "True"))
ENABLE_SUBGOAL_MEMORY = str_to_bool(os.getenv("ACTION_MODEL_ENABLE_SUBGOAL_MEMORY", "True"))
ACTION_MODEL_REQUEST_TIMEOUT_SEC = resolve_numeric_setting(
    config_path=CONFIG_PATH,
    yaml_key="llm_timeout_sec",
    env_keys=("ACTION_MODEL_REQUEST_TIMEOUT_SEC",),
    default=45,
)
