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

# Configuration settings
WIKI_DIRECTORY = os.getenv(
    "WIKI_DIRECTORY", 
    r"C:\Users\YOUR_USERNAME\Documents\GitHub\bugcraft\bugcraft\wiki\output_pages"
)

# Convert environment variables using the helper function
USE_WIKI = str_to_bool(os.getenv("USE_WIKI", "True"))
USE_SEARCH = str_to_bool(os.getenv("USE_SEARCH", "False"))
USE_MOB_CHECKER = str_to_bool(os.getenv("USE_MOB_CHECKER", "True"))
USE_REASONING_TRAJECTORY = str_to_bool(os.getenv("USE_REASONING_TRAJECTORY", "True"))
USE_ALTERNATE_SOLUTIONS = str_to_bool(os.getenv("USE_ALTERNATE_SOLUTIONS", "False"))
USE_FINAL_CLUSTERING = str_to_bool(os.getenv("USE_FINAL_CLUSTERING", "False"))
STEP_SYNTH_ENABLE_THINKING = str_to_bool(os.getenv("STEP_SYNTH_ENABLE_THINKING", "False"))
STEP_SYNTH_FORCE_SCHEMA_REPAIR = str_to_bool(os.getenv("STEP_SYNTH_FORCE_SCHEMA_REPAIR", "False"))
STEP_SYNTH_MAX_CONTEXT_CHARS = int(os.getenv("STEP_SYNTH_MAX_CONTEXT_CHARS", "12000"))
STEP_SYNTH_MAX_WEB_ITEMS = int(os.getenv("STEP_SYNTH_MAX_WEB_ITEMS", "6"))
STEP_SYNTH_MAX_ITEM_CHARS = int(os.getenv("STEP_SYNTH_MAX_ITEM_CHARS", "1200"))
STEP_SYNTH_MAX_CONTEXT_TOKENS = int(os.getenv("STEP_SYNTH_MAX_CONTEXT_TOKENS", "1400"))
STEP_SYNTH_MAX_REPORT_TOKENS = int(os.getenv("STEP_SYNTH_MAX_REPORT_TOKENS", "900"))
STEP_SYNTH_MAX_ITEM_TOKENS = int(os.getenv("STEP_SYNTH_MAX_ITEM_TOKENS", "180"))

# Numerical values
JUDGE_THRESHOLD = 7
SOURCE_MAX_ITERATION = 1
CONFIG_PATH = normalize_config_path()

_remote_cfg = resolve_remote_vllm_endpoint(
    config_path=CONFIG_PATH,
    backend_label="step_synth_shared",
)
STEP_SYNTH_BASE_URL = os.getenv("STEP_SYNTH_BASE_URL", _remote_cfg.base_url).rstrip("/")
STEP_SYNTH_API_KEY = os.getenv("STEP_SYNTH_API_KEY", _remote_cfg.api_key)
REMOTE_MODEL_NAME = os.getenv("STEP_SYNTH_MODEL_NAME", _remote_cfg.model_name)
RAW_STEP_SYNTH_MODEL_NAME = REMOTE_MODEL_NAME
MODEL_NAME = REMOTE_MODEL_NAME
STEP_SYNTH_REQUEST_TIMEOUT_SEC = resolve_numeric_setting(
    config_path=CONFIG_PATH,
    yaml_key="llm_timeout_sec",
    env_keys=("STEP_SYNTH_REQUEST_TIMEOUT_SEC",),
    default=45,
)
