# Parameter Inventory (2026-03-31)

민감한 값은 그대로 적지 않고 `set (redacted)` 또는 `empty`로 표기했다.

기본 로드 순서 요약:

1. `experiments/configs/config.yaml`
2. `.env`
3. 각 모듈의 코드 기본값
4. 실행 시 CLI 인자 / wrapper 인자

핵심 소스:

- `experiments/configs/config.yaml`
- `experiments/common/profile_config.py`
- `action_model/environment.py`
- `step_synth/environment.py`
- `experiments/baseline/runner.py`
- `experiments/ours_lite/runner.py`
- `workspaces/paper_pipeline/*.ps1`

## 1. Shared Experiment Config

Source: `experiments/configs/config.yaml`

| Key | Current Value | Meaning |
| --- | --- | --- |
| `bug_report_root` | `./bug_reports` | 버그 리포트 입력 루트 |
| `output_root` | `./experiments/results` | 결과 출력 루트 |
| `log_root` | `./logs` | 로그 출력 루트 |
| `use_trigger_extraction` | `true` | ours-lite trigger extraction 사용 여부 |
| `use_probe` | `true` | ours-lite probe 단계 사용 여부 |
| `use_pruning` | `true` | ours-lite pruning 사용 여부 |
| `use_remote_vllm` | `true` | remote vLLM 우선 사용 여부 |
| `use_local_ollama_fallback` | `true` | local Ollama fallback 사용 여부 |
| `remote_vllm_endpoint` | `http://127.0.0.1:18001/v1` | shared remote vLLM endpoint |
| `remote_vllm_model` | `bugcraft-qwen2.5-vl-7b-instruct` | remote vLLM model |
| `remote_vllm_api_key` | `empty in yaml` | 실제 값은 `.env` override 가능 |
| `local_ollama_endpoint` | `http://localhost:11434/v1` | local Ollama endpoint |
| `local_ollama_model` | `qwen2.5:7b` | local Ollama model |
| `local_ollama_api_key` | `empty` | local Ollama API key |
| `llm_timeout_sec` | `45` | LLM call timeout |
| `probe_timeout_sec` | `60` | probe timeout |
| `full_execution_timeout_sec` | `600` | ours-lite full execution timeout | **??**
| `probe_max_count` | `3` | 최대 probe 수 | **??**
| `pruning_threshold` | `1` | pruning threshold | **??**
| `run_baseline_also` | `false` | ours-lite run 안에서 baseline sidecar 실행 여부 |
| `stop_on_bug_error` | `false` | bug 하나 실패 시 전체 중단 여부 |

## 2. Experiment Profiles

Source: `experiments/common/profile_config.py`

| Profile | Runnable | Structured Output | Deterministic Parser Repair | Runtime State Filter | Menu Grounding | Subgoal Memory | Fallback Reclick | Heuristic Verifier | Setup Shortcut Commands | Meaning |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| `B0_ref` | `false` | `false` | `false` | `false` | `false` | `false` | `false` | `false` | `false` | BugCraft-like reference spec |
| `B0_H` | `true` | `true` | `true` | `false` | `false` | `false` | `false` | `false` | `false` | baseline-preserving hardening |
| `E1` | `true` | `true` | `true` | `true` | `true` | `true` | `true` | `true` | `false` | executor-level heuristic extension |
| `E2` | `true` | `true` | `true` | `false` | `false` | `false` | `false` | `false` | `true` | command-assisted setup overlay |

## 3. Action Model Environment

Source: `action_model/environment.py` + `.env`

| Key | Effective Value | Source | Meaning |
| --- | --- | --- | --- |
| `ACTION_MODEL_PROVIDER` | `local_vllm` | `.env` | action model backend selector |
| `MODEL_NAME` | `bugcraft-qwen2.5-vl-7b-instruct` | resolved from config / env | action model model name |
| `BASE_URL` | `http://127.0.0.1:18001/v1` | resolved from config / env | action model endpoint |
| `API_KEY` | `set (redacted)` | `.env` | action model API key |
| `MAKE_FULLSCREEN` | `False` | `.env` | attach 후 maximize 여부 |
| `SEPERATE_THOUGHT` | `False` | `.env` | thought/action 분리 호출 여부 |
| `USE_CORRECTION` | `True` | `.env` | correction path 사용 여부 |
| `USE_UNANNOTATED_IMAGES` | `False` | code default | unannotated image 사용 여부 |
| `USE_STRUCTURED_OUTPUT` | `True` | code default | structured output 사용 여부 |
| `STRUCTURED_OUTPUT_BACKEND` | `xgrammar` | code default | structured backend |
| `ENABLE_MENU_GROUNDING` | `True` | code default | 전역 env default, 실제 사용은 profile에 의해 제한 가능 |
| `ENABLE_SUBGOAL_MEMORY` | `True` | code default | 전역 env default, 실제 사용은 profile에 의해 제한 가능 |

## 4. Step Synth Environment

Source: `step_synth/environment.py` + `.env`

| Key | Effective Value | Source | Meaning |
| --- | --- | --- | --- |
| `WIKI_DIRECTORY` | `C:\\bugcraft\\bugcraft\\wiki\\output_pages` | `.env` | wiki output path |
| `USE_WIKI` | `True` | `.env` | wiki 사용 여부 |
| `USE_SEARCH` | `False` | `.env` | web search 사용 여부 |
| `USE_MOB_CHECKER` | `False` | `.env` | mob checker 사용 여부 |
| `USE_REASONING_TRAJECTORY` | `False` | `.env` | reasoning trajectory 사용 여부 |
| `USE_ALTERNATE_SOLUTIONS` | `False` | `.env` | alternate solutions 사용 여부 |
| `USE_FINAL_CLUSTERING` | `False` | `.env` | final clustering 사용 여부 |
| `STEP_SYNTH_MAX_CONTEXT_CHARS` | `12000` | code default | max context chars |
| `STEP_SYNTH_MAX_WEB_ITEMS` | `6` | code default | max web items |
| `STEP_SYNTH_MAX_ITEM_CHARS` | `1200` | code default | item char limit |
| `STEP_SYNTH_MAX_CONTEXT_TOKENS` | `1400` | code default | max context tokens |
| `STEP_SYNTH_MAX_REPORT_TOKENS` | `900` | code default | report token limit |
| `STEP_SYNTH_MAX_ITEM_TOKENS` | `180` | code default | item token limit |
| `STEP_SYNTH_BASE_URL` | `http://127.0.0.1:18001/v1` | `.env` / resolver | step synth endpoint |
| `STEP_SYNTH_API_KEY` | `set (redacted)` | `.env` | step synth API key |
| `MODEL_NAME` | `bugcraft-qwen2.5-vl-7b-instruct` | `.env` / resolver | step synth model name |

## 5. Secret / Env Presence

Source: `.env`

| Key | Current Status |
| --- | --- |
| `TAVILY_API_KEY` | `dummy` |
| `VLLM_API_KEY` | `set (redacted)` |
| `BUGCRAFT_REMOTE_VLLM_ENDPOINT` | `http://127.0.0.1:18001/v1` |
| `BUGCRAFT_REMOTE_VLLM_MODEL` | `bugcraft-qwen2.5-vl-7b-instruct` |
| `BUGCRAFT_REMOTE_VLLM_API_KEY` | `set (redacted)` |
| `STEP_SYNTH_API_KEY` | `set (redacted)` |
| `ACTION_MODEL_API_KEY` | `set (redacted)` |
| `ICON_MODEL_PATH` | `C:\\bugcraft\\bugcraft\\action_model\\OmniParser\\weights\\icon_detect_v1_5\\model_v1_5.pt` |
| `FLORENCE_PATH` | `C:\\bugcraft\\bugcraft\\action_model\\OmniParser\\weights\\icon_caption_florence` |
| `KILL_MINECRAFT_RELATED_ON_EXIT` | `False` |

## 6. Baseline CLI Defaults

Source: `experiments/baseline/runner.py`

| Arg | Default | Meaning |
| --- | --- | --- |
| `--config` | `experiments/configs/config.yaml` | config path |
| `--profile` | `B0_H` | baseline executor profile |
| `--bug-ids` | `None` | optional subset |
| `--skip-step-synth` | `False` | cached executor-only run |
| `--raw-context-json` | `None` | cached raw context path |
| `--steps-json` | `None` | cached steps path |
| `--runner-mode` | `automatic_shared_runner` | execution runner mode |
| `--require-comparable-runner` | `False` | comparable runner gate |
| `--operator-assist` | `none` | operator assist declaration |
| `--execution-environment-class` | `unspecified_local` | environment provenance class |
| `--execution-environment-label` | `""` | human-readable environment label |
| `--foreground-bootstrap-strategy` | `none` | preflight foreground bootstrap strategy |

## 7. Ours-Lite CLI Defaults

Source: `experiments/ours_lite/runner.py`

| Arg | Default | Meaning |
| --- | --- | --- |
| `--config` | `experiments/configs/config.yaml` | config path |
| `--bug-ids` | `None` | optional subset |
| `--skip-step-synth` | `False` | cached executor-only run |
| `--raw-context-json` | `None` | cached raw context path |
| `--steps-json` | `None` | cached steps path |
| `--runner-mode` | `automatic_shared_runner` | execution runner mode |
| `--require-comparable-runner` | `False` | comparable runner gate |
| `--operator-assist` | `none` | operator assist declaration |
| `--execution-environment-class` | `unspecified_local` | environment provenance class |
| `--execution-environment-label` | `""` | human-readable environment label |
| `--foreground-bootstrap-strategy` | `none` | preflight foreground bootstrap strategy |

## 8. Wrapper Defaults

### 8.1 Thin wrappers

Source: `workspaces/paper_pipeline/paper_run_baseline.ps1`, `paper_run_ours_lite.ps1`

| Wrapper | Value |
| --- | --- |
| `RepoRoot` | repo root (`..\\..`) |
| `Python` | `venv\\Scripts\\python.exe` |
| `PYTHONWARNINGS` | `ignore` |
| `ForwardArgs` | pass-through |

### 8.2 Full resume wrappers

Source: `workspaces/paper_pipeline/paper_run_baseline_full_resume.ps1`, `paper_run_ours_lite_full_resume.ps1`

| Key | Baseline Default | Ours-Lite Default | Meaning |
| --- | --- | --- | --- |
| `Profile` | `B0_H` | n/a | baseline profile |
| `BugIds` | `@()` | `@()` | empty means all bugs |
| `MaxAttemptsPerBug` | `2` | `2` | retries per bug |
| `MaxMinutesPerAttempt` | `20` | `20` | timeout per bug attempt |
| `PollIntervalSeconds` | `15` | `15` | child polling interval |
| `SkipExisting` | `False` | `False` | skip existing per-bug artifacts |
| `SessionLabel` | `""` | `""` | session label suffix |
| `PerBugRoot` | `experiments/results/baseline/.../per_bug` | `experiments/results/per_bug` | result artifact root |

## 9. Current Practical Defaults Used in Recent Runs

최근 실제 운영에서 자주 쓴 조합:

| Surface | Current Practical Value |
| --- | --- |
| baseline profile | `B0_H` |
| ours-lite profile | `E1` |
| shared model endpoint | `http://127.0.0.1:18001/v1` |
| shared model name | `bugcraft-qwen2.5-vl-7b-instruct` |
| step synth wiki | `enabled` |
| step synth search | `disabled` |
| baseline full resume | `MaxAttemptsPerBug=2`, `MaxMinutesPerAttempt=20`, `PollIntervalSeconds=15` |
| ours-lite full resume | `MaxAttemptsPerBug=2`, `MaxMinutesPerAttempt=15` or `20`, `PollIntervalSeconds=15` |

## 10. Where To Change What

| What you want to change | File |
| --- | --- |
| ours-lite pipeline behavior toggles | `experiments/configs/config.yaml` |
| baseline / extension capability boundary | `experiments/common/profile_config.py` |
| action model backend / fullscreen / structured output | `action_model/environment.py` |
| step synth wiki/search/token limits | `step_synth/environment.py` |
| baseline CLI defaults | `experiments/baseline/runner.py` |
| ours-lite CLI defaults | `experiments/ours_lite/runner.py` |
| baseline full-run timeout / retry policy | `workspaces/paper_pipeline/paper_run_baseline_full_resume.ps1` |
| ours-lite full-run timeout / retry policy | `workspaces/paper_pipeline/paper_run_ours_lite_full_resume.ps1` |
| API keys / endpoint override | `.env` |
