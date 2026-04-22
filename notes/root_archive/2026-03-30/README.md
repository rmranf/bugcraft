# Root Archive Note (2026-03-30)

This archive holds root-level files that were not part of the active code or
result contract and were moved out of the repo root to reduce workspace noise.

Moved from repo root:

- `docs/`
  - `FAILURE_LABELING_ASCII.md`
  - `failure_labeling_report.md`
  - `in_game_stabilization_ideas.md`
  - `OPENCODE_SETUP.md`
- `assets/`
  - `figshare_share_page.html`
  - `papers_bundle_2026-03-24.zip`
- `logs/`
  - `run_ours_lite_MC-161882.log`

Not moved:

- `error_counts.txt`
- `step_clusters_log.json`

Those two are still written by legacy `main.py` / `version_counter.py` paths and
should be treated as legacy diagnostic outputs until those paths are cleaned up.
