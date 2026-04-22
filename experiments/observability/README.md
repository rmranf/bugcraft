# Observability Layout

This folder defines the recommended logging split between local client-side traces and server-side operational logs.

## Local artifacts

The local pipelines write per-bug artifacts under the run output roots:

- `experiments/results/debug/<BUG_ID>/`
- `experiments/results/baseline/debug/<BUG_ID>/`

Recommended files:

- `context.json`
- `extractor_trace.json`
- `probe_generation_trace.json`
- `probe_execution.json`
- `pipeline_trace.json`
- `baseline_trace.json`
- `run_failure.json`

## What local traces should contain

- bug id and issue path
- bug report text
- config snapshot
- step synthesis output
- LLM request payload
- endpoint and model name
- whether auth header was present
- raw response text/body
- validation error
- retry response
- normalized CTSLite
- generated probes
- pruning decision
- full execution result

## What server logs should contain

Server logs should stay operational rather than semantic.

- request timestamp
- endpoint
- status code
- latency
- model name
- tokens or throughput if available
- GPU utilization and memory
- concurrent request count if available
- worker restart / OOM / timeout / 5xx events

## What server logs do not need

- full prompt body
- full response body
- reasoning text

Those should remain in local traces instead.
