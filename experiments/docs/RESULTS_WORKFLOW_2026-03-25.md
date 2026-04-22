# Results Workflow (2026-03-25)

This workflow is for comparing local BugCraft results, model variants, and execution spot-checks.

## Input Files

- extractor eval JSON
  - example: [`latest.json`](/c:/bugcraft/bugcraft/experiments/results_test/extractor_eval/latest.json)
- descriptor review CSV
  - template: [`extractor_eval_review_template.csv`](/c:/bugcraft/bugcraft/experiments/templates/extractor_eval_review_template.csv)
- execution spot-check CSV
  - template: [`execution_spotcheck_template.csv`](/c:/bugcraft/bugcraft/experiments/templates/execution_spotcheck_template.csv)

## Plotting Script

Use:

```powershell
.\venv\Scripts\python.exe experiments\tools\result_analysis.py --extractor-eval 14b=experiments\results_test\extractor_eval\latest.json
```

For multiple model comparisons:

```powershell
.\venv\Scripts\python.exe experiments\tools\result_analysis.py --extractor-eval 14b=path\to\14b.json 7b=path\to\7b.json
```

To include execution spot-check comparison:

```powershell
.\venv\Scripts\python.exe experiments\tools\result_analysis.py --extractor-eval 14b=path\to\14b.json 7b=path\to\7b.json --execution-csv experiments\templates\execution_spotcheck_template.csv
```

## Output Artifacts

Generated under [`experiments/results_analysis`](/c:/bugcraft/bugcraft/experiments/results_analysis):

- `extractor_metrics_comparison.csv`
- `extractor_metric_comparison.png`
- `<label>_uncertainty_categories.png`
- `execution_success_by_descriptor_label.png` if execution CSV is provided

## Recommended Comparison Table

For model-to-model comparison, keep:

- model label
- uncertainty_non_zero_rate
- uncertainty_generic_rate
- comment_drift_flag_rate
- descriptor_probe_possible_rate
- unsupported_strong_claim_rate
- role_vs_identity_confusion_rate
- order_over_assertion_rate

## Recommended Human Workflow

1. Save each model's extractor eval JSON under a stable filename.
2. Fill the descriptor review CSV for the chosen audit slice.
3. Fill the execution spot-check CSV for the 9-case subset.
4. Run `result_analysis.py` to regenerate comparison plots.
5. Use the generated CSV and PNG files directly in results drafting.
