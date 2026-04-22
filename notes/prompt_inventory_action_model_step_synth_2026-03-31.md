# Prompt Inventory: Step Synth + Action Model

기준 시점: 2026-03-31 KST

## 1. 한 줄 요약

- `step_synth`는 버그 리포트에서 S2R/step cluster를 만드는 프롬프트 묶음이다.
- `action_model`은 step cluster와 스크린샷을 보고 다음 thought/action/reflection을 만드는 프롬프트 묶음이다.
- 현재 baseline/B0_H 기준으로는 `step_synth`도 보수 설정을 쓰고, `action_model`도 `use_correction=True`, `structured_output=True`를 쓰지만 menu grounding 같은 확장 행동은 꺼져 있다.

## 2. 실제 프롬프트 파일 위치

### Step Synth

- `step_synth/prompts.py`
- `step_synth/chains.py`
- `step_synth/analyze.py`
- `step_synth/cli.py`
- `step_synth/environment.py`

### Action Model

- `action_model/prompts.py`
- `action_model/prompts_annotated.py`
- `action_model/chains.py`
- `action_model/action_model_agent.py`
- `action_model/environment.py`

## 3. 현재 어떤 프롬프트 세트가 실제로 쓰이나

### Baseline (`B0_H`)

- executor profile: `B0_H`
- step synth profile: `B0_H`
- command shortcut setup: `False`
- structured output: `True`
- deterministic parser repair: `True`
- menu grounding: `False`
- subgoal memory: `False`

근거:
- `experiments/baseline/runner.py`
- `experiments/common/profile_config.py`
- `step_synth/cli.py`
- `action_model/action_model_agent.py`

### Ours-lite (`E1`)

- executor profile: `E1`
- step synth profile: 여전히 `B0_H`
- action model 쪽만 heuristic extension capability를 켠다
- step synth는 command-assisted overlay가 아니라 baseline 쪽 step synth를 그대로 쓴다

근거:
- `experiments/ours_lite/pipeline.py`
- `experiments/common/profile_config.py`

### 중요한 토글

#### Step Synth env

- `USE_WIKI=True`
- `USE_SEARCH=False`
- `USE_MOB_CHECKER=True`
- `USE_REASONING_TRAJECTORY=True`
- `USE_ALTERNATE_SOLUTIONS=False`
- `USE_FINAL_CLUSTERING=False`

출처:
- `step_synth/environment.py`

#### Action Model env

- `SEPERATE_THOUGHT=False`
- `USE_CORRECTION=True`
- `USE_STRUCTURED_OUTPUT=True`
- `USE_UNANNOTATED_IMAGES=False`라는 이름처럼 보이지만 실제 값은 `USE_ANNOTATED_IMAGES` env를 반대로 읽는 구조라 코드 확인이 필요
- env에 menu grounding/subgoal memory 기본값은 `True`지만, 실제 comparable 실행에서는 profile이 우선한다

출처:
- `action_model/environment.py`
- `action_model/action_model_agent.py`

## 4. Step Synth 프롬프트 구조

`step_synth/chains.py`가 실제 prompt -> LLM -> parser 체인을 만든다.

### 4.1 검색 질의 생성

- prompt: `query_gen_prompt`
- 위치: `step_synth/prompts.py`
- 체인: `query_chain`
- 입력:
  - `{bug_report}`
- 출력:
  - 검색 query 문자열 배열

역할:
- 버그 리포트에서 wiki/search용 기술 질의를 만든다.

### 4.2 위키 노드 추출 / 정제

- prompt: `node_extract_prompt`
- prompt: `node_distill_prompt`
- 체인:
  - `node_extract_chain`
  - `node_distill_chain`
- 입력:
  - `{bug_report}`
  - `{node_list}`
- 출력:
  - `nodes: List[str]`

역할:
- 버그 리포트에서 wiki/documentation에 해당하는 개체 이름을 뽑고
- 그중 관련 노드만 줄인다.

추가로 `process_wiki()`는 항상 아래도 붙인다.
- `Java Edition <version>`
- `Game mode`
- `Commands`
- `Game rule`
- `Experiments`

위치:
- `step_synth/analyze.py`

### 4.3 외부 정보 reasoning trajectory

- prompt: `reasoning_trajectory_prompt`
- 체인: `reasoning_trajectory_chain`
- 입력:
  - `{bug_report}`
  - `{content}`
- 출력:
  - 외부 자료에서 bug report가 직접 말하지 않은 relevant hint 텍스트

역할:
- 위키/검색 결과에서 bug report가 빠뜨린 조건만 뽑는다.

### 4.4 초기 S2R 생성

- prompt builder:
  - `build_initial_s2r_prompt(...)`
- base prompt:
  - `initial_s2r_prompt`
- 체인:
  - `s2r_chain`
- 입력:
  - `{bug_report}`
- 출력:
  - JSON dict 스타일 step 목록 텍스트

핵심 지시:
- launch부터 crash까지 end-to-end step 작성
- bug report에 있던 command는 그대로 보존
- baseline에서는 새로운 shortcut command를 함부로 넣지 않음
- E2에서만 setup shortcut command 허용

중요한 policy addendum:
- `BASELINE_COMMAND_POLICY_ADDENDUM`
- `E2_COMMAND_POLICY_ADDENDUM`

### 4.5 S2R 보강 / 대안 / mob checker

- prompt: `alternate_soln_prompt`
- prompt: `mob_checker_prompt`
- prompt: `enhance_s2r_prompt`
- prompt: `crash_checker_prompt`

체인:
- `alternate_soln_chain`
- `mob_checker_chain`
- `enhance_s2r_chain`
- `crash_checker_chain`

역할:
- alternate suggestion이나 mob 관련 suggestion을 만든 뒤
- `crash_checker`가 crash를 막는 제안인지 검사하고
- 괜찮으면 `enhance_s2r`로 기존 S2R에 반영한다.

현재 기본값:
- `USE_ALTERNATE_SOLUTIONS=False`
- `USE_MOB_CHECKER=True`

즉 현재는 보통 `mob_checker -> crash_checker -> enhance_s2r` 경로가 켜져 있다.

### 4.6 Step cluster 생성 / 재배치

- prompt: `step_cluster_prompt`
- prompt: `cluster_check_prompt`
- prompt: `cluster_rewrite_prompt`

체인:
- `step_cluster_chain`
- `cluster_check_chain`
- `cluster_rewrite_chain`

역할:
- S2R를 4개 step cluster로 묶고
- cluster title과 step 배치가 맞는지 검사하고
- 필요하면 step을 다시 옮긴다.

출력 계약:
- `step_clusters` key를 가진 실제 JSON instance
- schema 출력 금지

### 4.7 이미지 / 비디오 기반 cluster 선택

- prompt: `step_selection_prompt`
- prompt: `video_step_prompt`
- prompt: `running_summary_prompt`
- prompt: `final_cluster_prompt`

체인:
- `step_selection_chain`
- `video_step_chain`
- `running_summary_chain`
- `final_cluster_chain`

역할:
- 이미지/비디오 증거가 있을 때 어떤 cluster가 해당되는지 고른다.

현재 기본값:
- `USE_FINAL_CLUSTERING=False`

## 5. Step Synth 실제 호출 순서

`step_synth/analyze.py` 기준:

1. `process_wiki()`
2. 선택적으로 `search_iterations()`
3. `generate_s2r()`
4. `enhance_s2r()`
5. `process_clusters()`
6. `refine_clusters()`
7. 선택적으로 `evaluate_images()`, `evaluate_videos()`, `final_clustering()`

즉 실제 baseline 경로에서는 보통:

`bug report -> wiki RAG -> reasoning trajectory -> initial S2R -> mob checker enhancement -> step clustering`

## 6. Action Model 프롬프트 구조

`action_model/chains.py`가 실제 prompt -> LLM -> parser 체인을 만든다.

프롬프트 파일은 두 종류가 있다.

- `action_model/prompts.py`
- `action_model/prompts_annotated.py`

선택 기준:
- `USE_UNANNOTATED_IMAGES`가 `True`면 `prompts.py`
- 아니면 `prompts_annotated.py`

실제 입력 슬롯은 `action_model/action_model_agent.py`에서 채운다.

### 6.1 Thought prompt

- prompt: `thought_prompt`
- 체인: `thought_chain`
- 출력: plain text thought

입력:
- `{annotation_table}`
- `{annotated_image_data}`
- `{unannotated_image_data}` if enabled
- `{step_clusters}`
- `{current_step_title}`
- `{trajectory}`

역할:
- 현재 cluster에서 다음 한 단계 계획만 말한다.

핵심 지시:
- command를 우선 사용
- click_place는 초기 annotated screenshot에서만 신뢰
- unannotated image로 먼저 시각 확인 후 annotated index 매칭

### 6.2 Action prompt

- prompt: `action_prompt`
- 체인: `action_chain`
- 출력: `CommandList`

출력 schema:
- `{"command_list": ["..."]}`

역할:
- thought를 실제 command array로 변환한다.

지원 명령:
- `command(text)`
- `press(key, duration)`
- `click_place(index)`

### 6.3 Thought + Action combined prompt

- prompt: `thought_action_prompt`
- 체인: `thought_action_chain`
- 출력: `Thought_Action`

출력 schema:
- `{"thought": "...", "command_list": ["..."]}`

현재 기본값:
- `SEPERATE_THOUGHT=False`

즉 실제 기본 실행에서는 separate thought/action 두 번이 아니라
`thought_action_prompt` 한 번으로 같이 생성하는 경우가 많다.

### 6.4 Self-correction prompt

- prompt: `self_correction_prompt`
- 체인: `self_correction_chain`
- 출력: `JudgmentModel`

출력 schema:
- `{"reasoning": "...", "classification": "CORRECT|INCORRECT"}`

역할:
- 방금 만든 action이 thought와 trajectory에 맞는지 판단한다.

현재 기본값:
- `USE_CORRECTION=True`

즉 action 생성 뒤 self-correction이 한 번 더 돈다.

### 6.5 Action correction prompt

- prompt: `action_correction_prompt`
- 체인: `action_correction_chain`
- 출력: 수정된 `Thought_Action`

역할:
- self-correction이 `INCORRECT`라고 판정하면
- feedback을 넣고 thought/action을 다시 생성한다.

### 6.6 Reflection prompt

- prompt: `reflection_prompt`
- 체인: `reflection_chain`
- 출력: `ReflectionModel`

출력 schema:
- `{"reflection": "...", "classification": "SUCCESS|FAILURE|MOVE_TO_NEXT_CLUSTER"}`

입력:
- action 이후 screenshot
- `{step_clusters}`
- `{current_step_title}`
- `{trajectory}`
- `{thought}`
- `{action}`

역할:
- 현재 action이 성공했는지, 실패했는지, 다음 cluster로 넘어가도 되는지 판단한다.

### 6.7 Cluster verification prompt

- prompt: `cluster_verification_prompt`
- 체인: `cluster_verification_chain`
- 출력: `JudgmentModel`

출력 schema:
- `{"reasoning": "...", "classification": "CORRECT|INCORRECT"}`

역할:
- reflection이 `MOVE_TO_NEXT_CLUSTER`라고 했을 때
- trajectory를 다시 보고 진짜로 cluster 완료인지 검증한다.

## 7. Action Model 실제 호출 순서

`action_model/action_model_agent.py` 기준:

1. screenshot 생성
2. annotation table 생성
3. `thought_chain` 또는 `thought_action_chain`
4. 선택적으로 `self_correction_chain`
5. 필요 시 `action_correction_chain`
6. macro API로 command dispatch
7. action 후 screenshot
8. `reflection_chain`
9. 필요 시 `cluster_verification_chain`

실제 기본 경로는 보통:

`thought_action -> self_correction -> execute -> reflection -> cluster_verification`

## 8. Structured output / parser 관련

### Step Synth

- `PydanticOutputParser`를 많이 쓴다
- `step_clusters`, `nodes`, `judgment`, `step_selection` 등에 schema가 붙는다
- comparable entrypoint가 아닐 때는 schema repair가 허용된다

핵심:
- `step_synth/chains.py`

### Action Model

- `guided_json` 기반 structured output을 쓴다
- backend는 env의 `ACTION_MODEL_STRUCTURED_BACKEND`
- command/reflection/judgment/thought_action에 schema가 붙는다
- deterministic parser repair가 켜져 있으면
  - code fence 제거
  - JSON candidate 추출
  - enum token recovery
  - command list normalization
같은 제한적 복구를 한다

핵심:
- `action_model/chains.py`
- `action_model/parser_utils.py`

## 9. baseline vs ours-lite 프롬프트 차이

### Step Synth

- baseline/B0_H: `allow_setup_shortcut_commands=False`
- ours-lite/E1: step synth 자체는 여전히 `B0_H` profile을 사용
- 즉 ours-lite라고 해서 step synth prompt가 자동으로 더 공격적으로 바뀌지는 않는다

### Action Model

- baseline/B0_H
  - correction on
  - structured output on
  - deterministic parser repair on
  - menu grounding off
  - subgoal memory off
  - fallback reclick off

- ours-lite/E1
  - baseline 조건 위에
  - runtime state annotation filtering on
  - menu grounding on
  - subgoal memory on
  - fallback reclick on
  - heuristic verifier on

즉:
- `step_synth`는 거의 baseline 쪽 prompt policy 유지
- `action_model executor behavior`에서만 ours-lite 확장이 붙는다

## 10. 진짜로 보면 좋은 파일

- `step_synth/prompts.py`
- `step_synth/chains.py`
- `step_synth/analyze.py`
- `action_model/prompts.py`
- `action_model/chains.py`
- `action_model/action_model_agent.py`
- `experiments/common/profile_config.py`

## 11. 아주 짧은 결론

- `step_synth` 프롬프트는 S2R를 만들고 cluster로 묶는 쪽
- `action_model` 프롬프트는 screenshot + trajectory를 보고 다음 행동을 만드는 쪽
- baseline과 ours-lite의 큰 차이는 step_synth보다 action_model executor capability에서 난다
