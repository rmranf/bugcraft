# S2R Harness Experiment Team Brief

## 목적

executor harness v1/v2 이후 다음 단계는 planning-side harness, 즉 `S2R Harness`이다.

현재 해석:

- executor harness v1/v2 구현 및 기본 검증은 완료
- runtime 차원에서는 loop 감소, bad command 반복 차단, failure reason 명확화 효과가 확인됨
- 하지만 success 자체를 안정적으로 끌어올리기에는 부족함
- 현재 병목은 execution infra보다 `step/action semantics`와 `plan quality` 쪽에 더 가까움

한 줄 목표:

`executor 하네스로 runtime 불안정을 줄인 다음, 이제 S2R Harness로 execution 전에 bad plan 자체를 줄인다.`

## 1. 현재 step_synth 관련 핵심 파일 목록

핵심 step_synth 경로:

- `step_synth/analyze.py`
  - `generate_s2r(...)` at line 73
  - `enhance_s2r(...)` at line 89
  - `process_clusters(...)` at line 130
  - `refine_clusters(...)` at line 137
- `step_synth/cli.py`
  - `FileProcessor.process_files(...)` at line 42
  - `FileProcessor.analyze(...)` at line 220
- `step_synth/chains.py`
  - `step_cluster_chain`
  - `cluster_check_chain`
  - `cluster_rewrite_chain`
  - parser/schema-repair path
- `step_synth/utils.py`
  - `remove_backslashes(...)`

Plan handoff / execution bridge:

- `experiments/ours_lite/baseline_bridge.py`
  - `synthesize_steps(...)` at line 110
  - `dict_to_array(...)` converts cluster dict to final list form
- `experiments/ours_lite/pipeline.py`
  - `run_single(...)` at line 534
  - `write_json(artifact_dir / "steps.json", bug_context.steps)` at lines 496 and 594
- `experiments/baseline/runner.py`
  - baseline path writes final `steps.json` at line 470

Execution-side command repair / runtime harness context:

- `action_model/action_model_agent.py`
- `action_model/chains.py`
- `action_model/parser_utils.py`
- `action_model/executor_harness_v1.py`
- `action_model/executor_harness_v2.py`

## 2. 현재 S2R 구조와 최종 plan 확정 지점

현재 구조:

```text
Bug Report
-> raw context load
-> step_synth
   -> wiki/search augmentation
   -> initial S2R generation
   -> optional enhancement
   -> cluster check / rewrite
-> final step plan
-> execution
```

실제 코드 기준 flow:

1. `baseline_bridge.load_raw_bug_context(...)`
   - issue.json, description, comments, attachments를 읽어 `BugContext` 생성
2. `baseline_bridge.synthesize_steps(...)`
   - `file_processor.analyze(...)` 호출
3. `step_synth.cli.FileProcessor.process_files(...)`
   - `generate_s2r(...)`
   - `enhance_s2r(...)`
   - `process_clusters(...)`
   - `refine_clusters(...)`
   - `remove_backslashes(...)`
4. `baseline_bridge.dict_to_array(...)`
   - 클러스터 dict를 최종 리스트형 step plan으로 변환
5. `pipeline.py` 또는 `baseline/runner.py`
   - `steps.json` 기록
   - execution으로 전달

최종 plan이 논리적으로 거의 끝나는 지점:

- `step_synth/cli.py:171-173`
  - `clusters = process_clusters(s2r)`
  - `clusters = refine_clusters(clusters)`
  - `clusters = remove_backslashes(clusters)`

최종 plan이 실행용으로 사실상 확정되는 지점:

- `experiments/ours_lite/baseline_bridge.py:123-124`
  - `steps = dict_to_array(file_processor.analyze(...))`

최소 변경 삽입 지점:

- Option A, 가장 안전한 위치:
  - `experiments/ours_lite/pipeline.py`
  - `bug_context = synthesize_steps(...)` 직후
  - `write_json(artifact_dir / "steps.json", bug_context.steps)` 직전
- Option B, 더 논리적으로 깔끔한 위치:
  - `step_synth/cli.py`
  - `remove_backslashes(clusters)` 직후

권장:

- 첫 구현은 Option A
- 이유: baseline vs S2R Harness 비교가 쉬움, code churn이 작음, `pass/tagged/reject` 로깅이 간단함

## 3. step plan 실제 JSON 구조

현재 최종 plan 구조는 다음과 같다.

```json
[
  {
    "title": "Cluster Title",
    "steps": [
      "Step text 1",
      "Step text 2"
    ]
  }
]
```

현재 plan 구조의 특징:

- cluster list 기반
- 각 cluster는 `title`과 `steps`만 가짐
- 별도 `environment_spec` 필드는 없음
- 별도 `preconditions` 필드는 없음
- command는 구조화된 object가 아니라 step string 안에 plain text로 들어감

## 4. bug report input / synthesized plan 예시

### Example A: `MC-161882`

Source:

- input context: `experiments/results/baseline/b0-h/bugcraft-qwen2.5-vl-7b-instruct/debug/MC-161882/context.json`

Bug report excerpt:

- version: `19w39a`
- title: `Viewing 'potion' effect from bee sting crashes game`
- original report 핵심:
  - bee에 쏘이기
  - inventory 열기

Synthesized plan excerpt:

- `World Creation`
  - Launch Minecraft in Java Edition 19w39a.
  - Create a new world with cheats enabled and set to Flatworld (16x16).
- `Mode Switching`
  - Enter creative mode.
- `Bee Interaction`
  - Spawn a bee near the player using the command: `/summon bee ~ ~ ~ {CustomName:"Bee"}`
  - Get stung by the bee.

왜 중요한가:

- 짧은 원본 보고서에 없는 환경 가정이 plan에 추가됨
- `cheats`, `flatworld`, `creative`, `summon` command가 plan 단계에서 이미 삽입됨

### Example B: `MC-184730`

Source:

- input context: `experiments/results/baseline/b0-h/qwen3.5-9b-local/debug/MC-184730/context.json`

Bug report excerpt:

- version: `20w21a`
- title: `Some Superflat presets crash immediately when trying to generate them`

Synthesized plan excerpt:

- `Configure World Settings`
  - Click the 'More World Options...' button to expand the advanced settings.
  - In the 'World Type' dropdown menu, select 'Superflat'.
  - In the 'Superflat Presets' dropdown menu, select 'Tunneler's Dream'.

왜 중요한가:

- exact preset 의존
- `Superflat`, `Tunneler's Dream` 같은 environment/preset 조건이 핵심
- menu naming / ordering 체크 후보

### Example C: `MC-270475`

Source:

- input context: `experiments/results/baseline/b0-h/qwen3.5-9b-local/debug/MC-270475/context.json`
- synthesized steps: `experiments/results/baseline/b0-h/qwen3.5-9b-local/debug/MC-270475/steps.json`

Bug report excerpt:

- version: `24w14a`
- title: `Container component slot -1 crash`
- report 자체가 command-driven crash repro임

Synthesized plan excerpt:

- `Configure New World Settings`
  - Ensure the 'Allow Cheats' option is set to 'ON'.
  - In the 'Game Mode' dropdown, select 'Creative'.
  - In the 'World Type' dropdown, select 'Flat'.
- `Execute Crash Command and Verify`
  - Type the following command exactly as written into the chat and press Enter:
    `/give @s chest[minecraft:container=[{slot:-1,item:{id:'stone'}}]]`

왜 중요한가:

- direct command-heavy repro
- step text 안에 full command가 embedded
- obvious malformed / version-sensitive command sanity 후보

### Example D: `MC-249712`

Source:

- input context: `experiments/results/debug/MC-249712/context.json`
- synthesized steps: `experiments/results/debug/MC-249712/steps.json`

Bug report excerpt:

- version: `22w13a`
- title: `Chunk loading error/internal server desync`

Synthesized plan excerpt:

- `World Setup and Entry`
  - Create a new world with the following settings:
    Game Mode `Creative`, Difficulty `Peaceful`, World Type `Superflat`, `Allow Cheats` enabled.
- `Teleportation Execution`
  - Execute the command `/tp @s 2500 100 3000`

왜 중요한가:

- explicit environment requirements가 step text에 강하게 드러남
- precondition/environment spec completion에 매우 적합

### Example E: `MC-271461`

Source:

- input context: `experiments/results/debug/MC-271461/context.json`
- synthesized steps: `experiments/results/debug/MC-271461/steps.json`

Bug report excerpt:

- version: `24w18a`
- title: `Interacting with certain villagers with the villager trade rebalance enabled causes client crash`

Synthesized plan excerpt:

- `World Setup`
  - In the 'Game Mode' dropdown, select 'Creative'
  - In the 'World Type' dropdown, select 'Flat'
  - Ensure the 'Enable Command Blocks' option is checked
- `Villager Spawning and Preparation`
  - `/summon villager ...`
  - `/time set day`
  - `/data modify entity ...`
  - `/tp @p ~ ~1 ~`

왜 중요한가:

- experimental flag / required rule / command block 의존
- multiple embedded commands
- environment + command sanity를 동시에 보기 좋음

## 5. cluster check / rewrite가 끝나고 final plan이 확정되는 지점

cluster/rewrite 종료 지점:

- `step_synth/analyze.py`
  - `process_clusters(...)` line 130
  - `refine_clusters(...)` line 137
- `step_synth/cli.py`
  - line 171: `clusters = process_clusters(s2r)`
  - line 172: `clusters = refine_clusters(clusters)`
  - line 173: `clusters = remove_backslashes(clusters)`

final plan 확정 지점:

- `experiments/ours_lite/baseline_bridge.py:123-124`
  - `steps = dict_to_array(file_processor.analyze(...))`

실행 직전 기록 지점:

- `experiments/ours_lite/pipeline.py:496`
- `experiments/ours_lite/pipeline.py:594`
- `experiments/baseline/runner.py:470`

따라서 S2R Harness v1을 넣기 가장 쉬운 위치는:

- `baseline_bridge.synthesize_steps(...)` 이후의 `BugContext.steps`
- 또는 `pipeline.run_single(...)`에서 `bug_context` 생성 직후

## 6. command 생성/보정이 현재 어느 단계에서 일어나는지

이 부분은 plan layer와 runtime layer를 구분해야 한다.

### Plan layer

step_synth는 현재 structured command object를 만들지 않는다.
plan 안에서 command는 plain text step string 안에 포함된다.

예:

- `/summon bee ~ ~ ~ {CustomName:"Bee"}`
- `/give @s chest[...]`
- `/tp @s 2500 100 3000`

즉 S2R Harness v1의 command checking은:

- step text에서 slash command substring을 추출
- family를 판별
- obvious malformed syntax를 flagging
- version/wiki 기준 sanity check

를 해야 한다.

### Runtime layer

실제 실행 가능한 `command("...")`, `click_place(...)`, `press(...)` 는 action model이 나중에 만든다.

관련 파일:

- `action_model/chains.py`
  - action DSL contract prompt at line 82 onward
  - `Never emit array-style actions ...` at line 96
  - `_normalize_action_command_list(...)` at line 174
  - `_parse_thought_action_from_text(...)` at line 349
  - `thought_action_parse_failed` path at line 421
- `action_model/parser_utils.py`
  - `extract_thought_action_text(...)` at line 111
  - `normalize_command_list(...)` at line 190
- `action_model/executor_harness_v2.py`
  - `command_family_fingerprint(...)` at line 583
  - `preflight_actions(...)` at line 667
  - `evaluate(...)` at line 729

즉:

- S2R Harness는 plan text의 command mentions를 검증
- executor harness는 actual runtime `command(...)` action을 canonicalize / block

## 7. bug별 environment gold 정보가 이미 일부라도 있는지

현재 상태:

- structured environment gold는 사실상 없음
- `action_model/executor_harness_v2.py`는 `experiments/configs/harness_v2_environment_specs`를 기대하지만
- 해당 디렉터리는 현재 populate되어 있지 않고, 실제 런에서는 `environment_spec_missing`으로 자주 스킵됨

즉:

- formal gold file: 없음
- implicit gold-like evidence: 있음

이미 있는 간접 소스:

- bug report description / comments
- synthesized `steps.json`
- execution trace와 reflection log
- 기존 정리 노트
  - `notes/s2r_harness_v1_recon_2026-04-16.md`

실무 해석:

- S2R Harness v1의 `Environment Spec Completer`는 처음엔
  - `manual seed gold + inferred tagged spec`
  - 형태로 시작하는 것이 현실적임

## 8. 버전별 command sanity 확인에 쓸 수 있는 현재 소스

가장 재사용 가치가 높은 소스:

1. 로컬 wiki command reference
- `experiments/results/tuning/wiki_command_reference_2026-04-13/wiki_command_reference_v1.json`
- manifest:
  - `experiments/results/tuning/wiki_command_reference_2026-04-13/wiki_command_reference_manifest_v1.json`
- build script:
  - `experiments/tools/build_wiki_command_reference_assets.py`

현재 이 reference는 family 5개를 포함:

- `gamemode`
- `give`
- `setblock`
- `summon`
- `tp`

원본 wiki pages:

- `wiki/output_pages/Commands_gamemode.txt`
- `wiki/output_pages/Commands_give.txt`
- `wiki/output_pages/Commands_setblock.txt`
- `wiki/output_pages/Commands_summon.txt`
- `wiki/output_pages/Commands_teleport.txt`
- plus generic pages:
  - `wiki/output_pages/Game mode.txt`
  - `wiki/output_pages/Game rule.txt`
  - `wiki/output_pages/Experiments.txt`

2. runtime harness command family logic
- `action_model/executor_harness_v2.py`
- `command_family_fingerprint(...)`
- repeated known-bad exact/family memory

3. historical invalid-command analysis
- `notes/command_semantic_failure_audit_2026-04-08.md`
- `notes/command_semantic_failure_audit_2026-04-08.csv`
- `notes/ours_lite_clean82_root_cause_audit_2026-04-08.csv`

권장:

- S2R Harness v1은 source 1을 primary sanity reference로 사용
- source 2는 plan-time family tagging에 later reuse
- source 3은 known-bad family seed list 추출에 활용

## 9. S2R Harness v1 범위

이번 단계 v1 범위는 다음 4개로 제한한다.

1. `Step Schema Validator`
- cluster list 존재 여부
- 각 cluster의 `title` 존재
- 각 cluster의 non-empty `steps`
- 최소 ordering sanity

2. `Precondition Checker`
- cheats 필요 여부
- creative/survival 필요 여부
- flat/superflat/default/world preset 필요 여부
- experimental option 필요 여부
- bug report와 step text에서 선행조건 추출

3. `Environment Spec Completer`
- `world_type`
- `game_mode`
- `cheats`
- `world_preset`
- `experimental_options`
- `required_rules`

4. `Command Sanity Checker`
- step text에서 command 후보 추출
- `/` prefix 정규화
- obvious malformed command 검출
- version/wiki 기준 명백히 이상한 command flagging
- known-bad command family seed 재사용 가능

이번 단계에서 하지 않을 것:

- executability scoring 정교화
- 자동 full-plan repair
- multi-plan search
- planner 재설계
- 대규모 학습/미세조정

## 10. validator output 제안

v1 output은 단순하게 유지한다.

권장 반환형:

```json
{
  "status": "pass|tagged|reject",
  "steps": [...],
  "tags": [...],
  "environment_spec": {...},
  "findings": [...]
}
```

권장 정책:

- `environment_spec_missing`:
  - `tagged`
- ambiguous precondition inference:
  - `tagged`
- obvious malformed command:
  - `reject`
- broken cluster schema:
  - `reject`

## 11. pilot bug subset 제안

기존 recon note 기준, 초기 12-bug subset이 가장 적절하다.

Source:

- `notes/s2r_harness_v1_recon_2026-04-16.md:370`

### Environment-heavy

- `MC-184730`
  - superflat preset selection
- `MC-197197`
  - superflat without preset
- `MC-198725`
  - invalid biome in superflat preset
- `MC-249712`
  - creative + peaceful + superflat + cheats

### Precondition-heavy

- `MC-161882`
  - short original report, synthesized plan adds cheats/flat/creative
- `MC-153355`
  - strong dependence on cheats + flat + command sequence
- `MC-271461`
  - command blocks + experiment flag

### Command-heavy

- `MC-270475`
  - direct crash command in report
- `MC-259240`
  - command-driven reproduction
- `MC-253402`
  - command syntax / precondition ambiguity

### Missing-step / wrong-order risk

- `MC-248926`
  - existing-world / relog / hardcore precondition chain
- `MC-260194`
  - traces already show premature `/gamemode creative` before setup completion

## 12. 비교 실험 구조

### A. Baseline

- current `S2R -> Execution`

### B. S2R Harness v1

- `S2R -> S2R Harness -> Execution Harness -> Execution`

활성 체크:

- schema validator
- precondition checker
- environment spec completer
- command sanity checker

기록할 것:

- plan이 execution 전 `pass/tagged/reject` 되었는지
- `environment_spec_missing` 비율
- malformed command 사전 검출 비율
- precondition 누락 검출 비율
- execution 이후 failure subtype 변화
- success / fail
- runtime overhead

특히 보고 싶은 사례:

- execution 전에 걸러진 명백한 bad plan
- flat / creative / cheats mismatch를 미리 잡은 사례
- bad command를 execution 전에 차단한 사례
- baseline에서는 loop/ambiguous failure였는데 S2R Harness 뒤에는 precondition/environment failure로 바뀐 사례

## 13. 최종 권고

지금 시점의 최적 next step:

1. `experiments/ours_lite/s2r_harness_v1.py` 같은 독립 모듈 추가
2. `pipeline.py`의 `bug_context = synthesize_steps(...)` 직후에 연결
3. `pass/tagged/reject`, `environment_spec`, `findings`를 artifact로 저장
4. 위 12-bug subset으로 baseline vs S2R Harness v1 비교

현재 결론:

- executor harness는 runtime instability를 줄이는 데 성공했다
- 다음 병목은 plan executability 자체다
- 따라서 S2R Harness v1은 `plan generator`를 `plan generator + lightweight plan validator`로 바꾸는 최소 단계여야 한다
