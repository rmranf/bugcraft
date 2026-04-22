## phase2 adapter online dev subset request

Use case:
- online dev subset for `ours-lite`
- keep `step_synth` on the base served model
- apply the trained `phase2` adapter only to the action-model side

Base step_synth serving:
- endpoint: `http://203.234.62.35:8002/v1`
- model: `qwen3.5-9b-local`

Adapter to serve:
- `/home/suho/bug_contract_lora_repo/lora_runs/contract_phase2_mixed`

What we need from the server:
1. an OpenAI-compatible endpoint for the phase2 adapter
2. the adapter-served model name
3. confirmation that:
   - chat/completions works
   - thinking is disabled or can be disabled the same way as before
   - image input compatibility is unchanged if relevant

Requested online dev subset:
- `MC-153355`
- `MC-154668`
- `MC-178259`
- `MC-259240`
- `MC-161882`
- `MC-269644`

Why this subset:
- reflection contract sentinel
- macro payload sentinel
- thought/action parse sentinel
- judgment sentinel
- two logic/loop sentinels

Local run command after server gives endpoint/model:

```powershell
.\workspaces\paper_pipeline\run_ours_lite_dev_subset_phase2_adapter.ps1 `
  -ActionModelEndpoint "<ADAPTER_ENDPOINT>" `
  -ActionModelName "<ADAPTER_MODEL_NAME>"
```

Expected interpretation:
- good if parser/payload/classification failures decrease
- good if failures migrate into logic-stage failures like `iteration_limit_exceeded`
- bad if malformed outputs disappear but actions become semantically worse
