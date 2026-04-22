# Harness V2 Verification Note

This note exists so a reviewer can verify the recent harness work from files and outputs instead of conversational summaries.

## One-command verification

From repo root:

```powershell
.\experiments\tools\verify_harness_v2_artifacts.ps1
```

Default target bug:

- `MC-161882`

Optional:

```powershell
.\experiments\tools\verify_harness_v2_artifacts.ps1 -BugId MC-161882
```

## What the script verifies

1. Required files exist
- `action_model/executor_harness_v1.py`
- `action_model/executor_harness_v2.py`
- `action_model/action_model_agent.py`
- `action_model/policy_extension.py`
- `action_model/chains.py`
- the four key tests
- latest per-bug result JSON

2. Key code hooks are present
- `EnvironmentSpec`
- `command_family_fingerprint`
- `handle_cluster_verification_result`
- `harness_v2_cluster_guard`
- menu-grounding text preference path

3. Key tests run
- `tests.test_executor_harness_v1`
- `tests.test_executor_harness_v2`
- `tests.test_action_model_judgment_parser`
- `tests.test_policy_extension_world_setup`

4. Latest runtime evidence is printed
- `experiments/results/per_bug/MC-161882.json`
- recent `harness_compare/*/summary.csv`
- recent `logs/action_log_MC-161882_*.log`

## Intended reviewer outcome

After running the script, a reviewer should be able to independently confirm:

- harness v1/v2 files exist
- the claimed verifier / loop guard / command-family blocking hooks are present
- the related tests pass locally
- the latest result artifacts really report the currently claimed failure mode and runtime numbers
