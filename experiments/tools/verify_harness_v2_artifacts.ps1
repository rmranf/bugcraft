param(
    [string]$BugId = "MC-161882"
)

$ErrorActionPreference = "Stop"

function Write-Section {
    param([string]$Title)
    Write-Host ""
    Write-Host "=== $Title ==="
}

function Assert-PathExists {
    param([string]$Path)
    if (-not (Test-Path -LiteralPath $Path)) {
        throw "Missing required path: $Path"
    }
}

$repoRoot = Split-Path -Parent $PSScriptRoot
$repoRoot = Split-Path -Parent $repoRoot
Set-Location $repoRoot

$requiredPaths = @(
    "action_model\executor_harness_v1.py",
    "action_model\executor_harness_v2.py",
    "action_model\action_model_agent.py",
    "action_model\policy_extension.py",
    "action_model\chains.py",
    "tests\test_executor_harness_v1.py",
    "tests\test_executor_harness_v2.py",
    "tests\test_action_model_judgment_parser.py",
    "tests\test_policy_extension_world_setup.py",
    "experiments\results\per_bug\$BugId.json"
)

Write-Section "Required Files"
foreach ($path in $requiredPaths) {
    Assert-PathExists $path
    Write-Host "OK  $path"
}

Write-Section "Key Harness V2 Symbols"
rg -n "handle_cluster_verification_result|command_family_fingerprint|repeated_known_bad_command_family|EnvironmentSpec|canonical_command" action_model\executor_harness_v2.py

Write-Section "Key Agent Integration Hooks"
rg -n "handle_cluster_verification_result|harness_v2_cluster_guard|cluster_guard\.decision|trajectory_steps\.append\(" action_model\action_model_agent.py

Write-Section "Menu Grounding / World Setup Hooks"
rg -n "_collect_matching_indices|More World Options|prefers_text_candidate_over_overlapping_icon" action_model\policy_extension.py tests\test_policy_extension_world_setup.py

Write-Section "Unit Tests"
.\venv\Scripts\python.exe -m unittest `
    tests.test_executor_harness_v1 `
    tests.test_executor_harness_v2 `
    tests.test_action_model_judgment_parser `
    tests.test_policy_extension_world_setup

Write-Section "Latest Per-Bug Result Summary"
@'
import json, pathlib, sys
bug_id = sys.argv[1]
path = pathlib.Path("experiments/results/per_bug") / f"{bug_id}.json"
data = json.loads(path.read_text(encoding="utf-8"))
summary = {
    "bug_id": data.get("bug_id"),
    "success": data.get("success"),
    "failure_code": data.get("failure_code"),
    "failure_subtype": data.get("failure_subtype"),
    "failure_source": data.get("failure_source"),
    "num_actions": data.get("num_actions"),
    "loop_flag": data.get("loop_flag"),
    "elapsed_time_sec": data.get("elapsed_time_sec"),
}
for key, value in summary.items():
    print(f"{key}: {value}")
'@ | .\venv\Scripts\python.exe - $BugId

Write-Section "Latest Harness Compare Summaries"
Get-ChildItem experiments\results\harness_compare -Directory |
    Sort-Object LastWriteTime -Descending |
    Select-Object -First 3 |
    ForEach-Object {
        Write-Host ""
        Write-Host "-- $($_.Name) --"
        $summaryPath = Join-Path $_.FullName "summary.csv"
        if (Test-Path -LiteralPath $summaryPath) {
            Get-Content $summaryPath
        } else {
            Write-Host "summary.csv missing"
        }
    }

Write-Section "Latest Action Logs"
Get-ChildItem "logs\action_log_${BugId}_*.log" |
    Sort-Object LastWriteTime -Descending |
    Select-Object -First 3 Name, LastWriteTime
