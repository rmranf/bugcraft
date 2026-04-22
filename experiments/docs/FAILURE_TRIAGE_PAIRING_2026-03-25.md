# Failure Triage Pairing

Use the two CSV templates together:

- `experiments/templates/server_failure_summary_template.csv`
- `experiments/templates/local_failure_summary_template.csv`

## Pairing key

Match records primarily by:

1. `date_kst`
2. `time_kst`
3. `bug_id`
4. `endpoint`

## Recommended workflow

1. Fill the local summary row first from:
   - `experiments/results/debug/<BUG_ID>/`
   - `experiments/results/baseline/debug/<BUG_ID>/`
   - `logs/action_log_*.log`
2. Fill the server summary row from:
   - `vllm.stdout.log`
   - `vllm.stderr.log`
   - `server_metrics.jsonl`
3. Compare the two rows side by side.
4. Assign the earliest plausible failing layer:
   - connection / availability
   - context overflow
   - payload format
   - model capability mismatch
   - runtime execution / action layer

## Local stage labels

- `step_synth`
- `extractor`
- `probe_generation`
- `probe_execution`
- `pruning`
- `full_execution`
- `action_model`
- `runtime`

## Payload type guidance

- `text_only`
- `multimodal_image`
- `json_extraction`
- `probe_generation`
- `unknown`

## Immediate priority fields

For `400 context overflow`:
- `request_body_chars`
- `message_count`
- `prompt_chars`

For `400 non-multimodal`:
- `payload_type`
- `image_included`
- `endpoint`
- `stage`

For `10061 connection refused`:
- exact `time_kst`
- `endpoint`
- `retry_used`

