# Server Monitoring Checklist (2026-03-25)

Use this checklist while remote extractor or execution-linked experiments are running.

## Before Run

- Confirm vLLM process is alive.
- Confirm `--api-key` is active on the server process.
- Confirm `/v1/models` returns `200` with bearer auth and `401` without auth.
- Confirm target model name matches local config.
- Confirm GPU memory headroom is acceptable before batch runs.

## During Run

- Watch for repeated `401`, `403`, or socket reset errors.
- Watch for long stalls on first-token latency.
- Watch for OOM, CUDA, or model reload messages in server logs.
- Watch for rate spikes when running large dataset evals.
- Watch for endpoint restarts or reverse-proxy errors.

## After Run

- Save server-side error logs for the run window.
- Record whether any retries or reconnect events happened.
- Record model name, port, and timestamp range used.
- Record whether output quality changed after a server restart.

## Minimal Log Capture

Keep these fields for each run:

- `run_name`
- `start_time`
- `end_time`
- `model_name`
- `endpoint`
- `auth_ok`
- `server_restart_seen`
- `oom_seen`
- `timeout_seen`
- `notes`

## Expected Local Inputs From This Repo

- [`latest.json`](/c:/bugcraft/bugcraft/experiments/results_test/extractor_eval/latest.json)
- execution logs under [`logs`](/c:/bugcraft/bugcraft/logs)
- baseline or ours-lite summaries under [`experiments/results`](/c:/bugcraft/bugcraft/experiments/results)
