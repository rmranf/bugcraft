# 인게임 단계 안정화 / context overflow 해결 아이디어 정리

## 문제 정의
- 인게임 단계에서 벌 찾기/소환/맞기/인벤토리 열기 같은 실제 트리거 행동이 안정적으로 실행되어야 함.
- 실행이 길어질수록 trajectory, annotation, reflection, verification prompt 누적으로 context overflow가 발생함.

## 핵심 방향
1. 행동 생성과 행동 실행을 분리하고, 인게임 행동을 "스킬/프리미티브" 단위로 관리한다.
2. 현재 상태를 먼저 관측하고 그다음 의사결정을 하도록 루프를 재구성한다.
3. 장기 trajectory를 그대로 쌓지 말고, subgoal 단위 요약 + 최근 window 유지로 계층형 메모리를 사용한다.
4. 긴 prompt 요청이 짧은 요청을 막지 않도록 serving 레벨의 긴 prefill 제어를 사용한다.

## 분야별 아이디어

### 1) 게임 AI / 로보틱스: Behavior Tree + Skill Primitive
- Behavior Tree(BT)는 원래 게임 AI에서 시작되었고, FSM보다 모듈화/재사용성이 좋아 복잡한 행동 제어에 널리 쓰인다.
- 로보틱스와 게임 AI 양쪽에서 BT는 조건-행동-복구 흐름을 넣기 좋다.
- 적용: "벌 소환" / "벌에게 접근" / "피격 확인" / "인벤토리 열기"를 각각 스킬 노드로 만들고, 실패 시 recovery branch를 둔다.

### 2) Utility AI / Deliberative BT
- Utility AI는 현재 상태에서 가능한 행동들에 점수를 매겨 가장 좋은 행동을 고른다.
- 한국 논문에서도 utility theory + deliberative BT를 결합하면 복잡한 게임 AI를 더 간결하게 구현할 수 있다고 설명한다.
- 적용: 인게임 단계에서 "벌이 보이면 접근", "벌이 없으면 소환", "poison 없으면 다시 유도"처럼 후보 행동 점수화를 붙인다.

### 3) GUI / 관측 중심 에이전트
- MGA는 long trajectory 의존이 error propagation을 키우고, decision-first 방식이 중요한 단서를 놓친다고 지적하면서 "observe first, then decide"를 제안한다.
- 적용: 매 step마다 과거 전체 기록을 먼저 읽고 결정하지 말고, 현재 screenshot + 구조화된 짧은 memory를 먼저 보고 행동을 고른다.

### 4) 메모리 연구: 계층형 메모리
- MemGPT는 working memory와 외부 memory를 분리하는 virtual memory 스타일을 제안한다.
- HiAgent는 subgoal로 working memory를 관리한다.
- HiMem은 hierarchical long-term memory를 제안한다.
- 적용: 최근 3~5 step만 raw로 유지하고, 그 이전은 subgoal summary로 압축한다.

### 5) 프롬프트 압축
- LongLLMLingua는 긴 프롬프트를 2x~6x 압축하면서 latency를 줄였다고 보고한다.
- 적용: reflection, annotation, 중복 screenshot 설명, 오래된 trajectory를 축약 규칙으로 자동 압축한다.

### 6) vLLM serving 최적화
- vLLM은 chunked prefill, long-prefill-token-threshold, max-long-partial-prefills로 긴 prompt가 짧은 요청을 막는 현상을 완화한다.
- prefix caching은 동일 prefix를 재사용해 중복 prefill 비용을 줄인다.
- 적용: action loop의 공통 prefix를 최대한 고정하고, 긴 prompt lane을 제어한다.

### 7) SRE / 분산시스템
- AWS, Google SRE는 backoff + jitter를 권장한다.
- circuit breaker는 같은 실패 패턴이 반복될 때 경로를 잠시 차단하고 fallback으로 전환하는 데 유용하다.
- 적용: screenshot failure, no-state-change, repeated misclick, repeated invalid action 시 즉시 같은 루프를 반복하지 말고 backoff 후 fallback 모드로 전환한다.

## 지금 바로 적용할 설계

### A. 인게임 행동을 스킬 단위로 쪼개기
- SpawnBee
- LocateBee
- ApproachBee
- GetStung
- VerifyPoison
- OpenInventory
- VerifyCrash

각 스킬은 아래를 가짐:
- applicability condition
- success criterion
- timeout / retry count
- recovery action

### B. Subgoal 관리
- Subgoal 1: world entry 완료
- Subgoal 2: bee 확보
- Subgoal 3: sting 확보
- Subgoal 4: inventory open
- Subgoal 5: crash 관찰

각 subgoal 종료 시 이전 대화는 5줄 이하 summary로 압축.

### C. 메모리 예산
- raw trajectory: 최근 3~5 step
- compact state summary: 1개
- annotation: top-k interactable only
- menu/in-game 모두 동일한 budget rule 적용

### D. 실패 복구
- same-screen/no-state-change 감지
- repeated invalid action 감지
- 2회 실패 시 fallback branch
- backoff + jitter

## 추천 우선순위
1. 인게임 행동을 스킬 primitive + success check로 쪼개기
2. recent-only + subgoal summary 메모리 적용
3. annotation top-k 축소
4. repeated failure에 recovery branch 추가
5. vLLM chunked prefill / long prompt 제어 / prefix caching 확인
