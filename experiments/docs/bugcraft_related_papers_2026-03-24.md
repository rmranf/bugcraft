# BugCraft / 게임 버그 재현 / 게임 QA 자동화 관련 논문 정리

업데이트 기준일: 2026-03-24

이 문서는 **BugCraft 기반 Minecraft crash bug reproduction 연구**를 진행할 때 바로 참고하고, 서버 GPT나 다른 LLM에 넣어도 되도록 정리한 **관련 연구 맵**이다.

---

## 0. 한눈에 보는 분류

### A. 가장 직접적으로 중요한 논문 (최우선)
1. **BugCraft: End-to-End Crash Bug Reproduction Using LLM Agents in Minecraft** (2025)
2. **Agentic Bug Reproduction for Effective Automated Program Repair at Google** (2025)
3. **Exploring LLM-based General Bug Reproduction / LIBRO** (2022)
4. **Feedback-Driven Automated Whole Bug Report Reproduction for Android Apps (ReBL)** (2024)
5. **Prompting Is All You Need: Automated Android Bug Replay with Large Language Models (AdbGPT)** (2023)

### B. 모바일/앱 버그 재현 계열 (문서 이해 + 재현 파이프라인 참고)
6. **Automatically Reproducing Android Bug Reports Using NLP and Reinforcement Learning** (2023)
7. **ReCDroid: Automatically Reproducing Android Application Crashes from Bug Reports** (2019)
8. **ReCDroid+: Automated End-to-End Crash Reproduction from Bug Reports for Android Apps** (2022)
9. **Combining Language and App UI Analysis for the Automated Assessment of Bug Reproduction Steps (AstroBR)** (2025)
10. **TreeMind: Automatically Reproducing Android Bug Reports via LLM-empowered Monte Carlo Tree Search** (2025)

### C. 게임 QA / 게임 버그 탐지 / 자동 탐색 계열 (환경 설계, baseline 설계 참고)
11. **Inspector: Pixel-Based Automated Game Testing via Exploration, Detection, and Investigation** (2022)
12. **Automatic Gameplay Testing and Validation with Curiosity-Conditioned Proximal Trajectories (CCPT)** (2022)
13. **Learning to Identify Perceptual Bugs in 3D Video Games** (2022)
14. **Automatic Bug Detection in Games using LSTM Networks** (2023)
15. **Curiosity Driven Multi-agent Reinforcement Learning for 3D Game Testing (cMarlTest)** (2025)
16. **Automated Bug Frame Retrieval from Gameplay Videos Using Vision-Language Models** (2025)
17. **Leveraging LLM Agents for Automated Video Game Testing (TITAN)** (2025)
18. **SAGE: Semantic-Aware Gray-Box Game Regression Testing with Large Language Models** (2025)

---

## 1. 최우선 핵심 논문

### 1) BugCraft: End-to-End Crash Bug Reproduction Using LLM Agents in Minecraft (2025)
- **왜 중요한가**: 우리 주제와 가장 직접적으로 맞닿아 있는 기준 논문.
- **핵심 아이디어**: 
  - Step Synthesizer가 버그 리포트를 구조화된 재현 단계(S2R)로 바꿈
  - Action Model이 Minecraft 안에서 실제로 실행해 crash를 유도
- **우리에게 주는 시사점**:
  - 게임 버그 재현을 LLM agent로 end-to-end 다룬 대표 사례
  - Step synthesis + execution 분리 구조는 그대로 reference baseline으로 쓰기 좋음
  - 우리의 ours-lite는 이 baseline 위에 lightweight pre-execution filtering layer를 얹는 식으로 설명 가능
- **주의해서 볼 부분**:
  - BugCraft-Bench 구성
  - step synthesizer 평가 방법
  - action model 제약
  - 성공률과 실패 원인 분석
- **링크**:
  - Abstract: https://arxiv.org/abs/2503.20036
  - PDF: https://arxiv.org/pdf/2503.20036

### 2) Agentic Bug Reproduction for Effective Automated Program Repair at Google (2025)
- **왜 중요한가**: 산업 환경에서 bug reproduction test(BRT) 생성이 실제 APR 성능 향상으로 이어짐을 보인 강력한 사례.
- **핵심 아이디어**:
  - 버그 리포트에서 재현 테스트를 생성
  - 생성된 테스트를 APR 시스템에 넣어 실제 repair 성능 향상
- **우리에게 주는 시사점**:
  - reproduction 자체가 목적이 아니라 downstream debugging/repair에도 가치가 있음을 주장 가능
  - "재현 가능성 확보"가 실질적 엔지니어링 가치가 있다는 근거
- **특히 볼 것**:
  - plausible BRT 지표
  - baseline(LIBRO) 대비 개선 구조
  - 산업 환경 제약
- **링크**:
  - Abstract: https://arxiv.org/abs/2502.01821
  - PDF: https://arxiv.org/pdf/2502.01821

### 3) Exploring LLM-based General Bug Reproduction (LIBRO) (2022)
- **왜 중요한가**: 자연어 bug report로부터 reproducing test 생성이라는 문제를 LLM으로 본격적으로 건드린 대표 초기 연구.
- **핵심 아이디어**:
  - bug report → failure reproducing test 생성
  - 실행/후처리로 test 정제
- **우리에게 주는 시사점**:
  - 버그 리포트 기반 재현 자동화 문맥의 foundational baseline
  - BugCraft나 BRT Agent를 이해할 때 출발점 역할
- **링크**:
  - Abstract: https://arxiv.org/abs/2209.11515
  - PDF: https://arxiv.org/pdf/2209.11515

### 4) Feedback-Driven Automated Whole Bug Report Reproduction for Android Apps (ReBL) (2024)
- **왜 중요한가**: step entity 중심이 아니라 **whole bug report**를 이용해 reproduction하는 방향을 강하게 보여줌.
- **핵심 아이디어**:
  - GPT-4 기반
  - 전체 bug report를 활용
  - feedback-driven loop 사용
- **우리에게 주는 시사점**:
  - 불완전하고 애매한 bug report를 통째로 다루는 전략 참고 가능
  - 실패 후 반영하는 loop 설계에 영감
- **링크**:
  - Abstract: https://arxiv.org/abs/2407.05165
  - PDF: https://arxiv.org/pdf/2407.05165

### 5) Prompting Is All You Need: Automated Android Bug Replay with Large Language Models (AdbGPT) (2023)
- **왜 중요한가**: training 없이 prompt engineering만으로도 bug replay가 가능하다는 강한 baseline.
- **핵심 아이디어**:
  - few-shot prompting
  - chain-of-thought 스타일 reasoning
  - hard-coded rule보다 prompt 중심
- **우리에게 주는 시사점**:
  - extractor/step synthesis에서 prompt design의 중요성
  - 작은 구조 변경만으로도 성능 차이가 날 수 있음을 보여줌
- **링크**:
  - Abstract: https://arxiv.org/abs/2306.01987
  - PDF: https://arxiv.org/pdf/2306.01987

---

## 2. 모바일/앱 버그 재현 계열

### 6) Automatically Reproducing Android Bug Reports Using Natural Language Processing and Reinforcement Learning (2023)
- **핵심 포인트**: NLP + RL로 실제 Android bug report 재현.
- **우리에게 의미**: bug report 해석과 environment search를 분리해서 보는 시각에 도움.
- **링크**:
  - Abstract: https://arxiv.org/abs/2301.07775

### 7) ReCDroid: Automatically Reproducing Android Application Crashes from Bug Reports (2019)
- **핵심 포인트**: bug report에서 GUI event를 추출하고 동적 탐색으로 crash를 재현.
- **우리에게 의미**: 오래된 classic baseline. "report text + guided exploration" 계보 정리에 꼭 필요.
- **링크**:
  - PDF: https://tingsu.github.io/files/ReCDroid.pdf
  - Tool repo: https://github.com/AndroidTestBugReport/ReCDroid

### 8) ReCDroid+: Automated End-to-End Crash Reproduction from Bug Reports for Android Apps (2022)
- **핵심 포인트**: ReCDroid 계열의 확장판. end-to-end crash reproduction 강화.
- **우리에게 의미**: end-to-end 자동화 파이프라인을 설명할 때 비교 축으로 좋음.
- **링크**:
  - PDF: https://par.nsf.gov/servlets/purl/10417711

### 9) Combining Language and App UI Analysis for the Automated Assessment of Bug Reproduction Steps (AstroBR) (2025)
- **핵심 포인트**: bug report의 S2R 문장을 LLM으로 추출하고, 앱 UI state model과 연결해 품질 평가.
- **우리에게 의미**: extractor 평가 관점에서 매우 중요. CTSLite extraction 검증 아이디어와 닿아 있음.
- **링크**:
  - Abstract: https://arxiv.org/abs/2502.04251
  - PDF: https://arxiv.org/pdf/2502.04251

### 10) TreeMind: Automatically Reproducing Android Bug Reports via LLM-empowered Monte Carlo Tree Search (2025)
- **핵심 포인트**: LLM + MCTS로 누락된 단계 추론과 UI 탐색을 결합.
- **우리에게 의미**: 향후 ours-lite 이후 확장 방향으로 좋음. planning/search 강화 방향 참고.
- **링크**:
  - Abstract: https://arxiv.org/abs/2509.22431

---

## 3. 게임 QA / 자동 탐색 / 버그 탐지 계열

### 11) Inspector: Pixel-Based Automated Game Testing via Exploration, Detection, and Investigation (2022)
- **핵심 포인트**:
  - screenshot/pixel만으로 game testing
  - exploration + key object detection + human-like investigation
- **우리에게 의미**:
  - 내부 정보 없이 gray-box 혹은 black-box 게임 테스트를 설계할 때 매우 중요
  - Minecraft 외 다른 게임으로 확장 논의를 할 때 근거가 됨
- **링크**:
  - Abstract: https://arxiv.org/abs/2207.08379
  - PDF: https://arxiv.org/pdf/2207.08379

### 12) Automatic Gameplay Testing and Validation with Curiosity-Conditioned Proximal Trajectories (CCPT) (2022)
- **핵심 포인트**: 전문가 trajectory 근처를 curiosity와 imitation으로 탐색해 gameplay issue 검출.
- **우리에게 의미**: pure free exploration보다 target-aware exploration이 QA에 더 유리하다는 관점 제공.
- **링크**:
  - Abstract: https://arxiv.org/abs/2202.10057

### 13) Learning to Identify Perceptual Bugs in 3D Video Games (2022)
- **핵심 포인트**: rendered screen만으로 perceptual bug 식별, WOB(World of Bugs) 플랫폼 제안.
- **우리에게 의미**: 게임 QA 연구에서 benchmark/platform 설계 논의를 할 때 중요.
- **링크**:
  - Abstract: https://arxiv.org/abs/2202.12884
  - PDF: https://arxiv.org/pdf/2202.12884

### 14) Automatic Bug Detection in Games using LSTM Networks (2023)
- **핵심 포인트**: 비디오/프레임 시계열로 perceptual bug를 anomaly detection.
- **우리에게 의미**: 재현 그 자체는 아니지만, 검출/triage 자동화 쪽 관련 연구로 묶기 좋음.
- **링크**:
  - PDF: https://arxiv.org/pdf/2312.08418

### 15) Curiosity Driven Multi-agent Reinforcement Learning for 3D Game Testing (cMarlTest) (2025)
- **핵심 포인트**: multi-agent curiosity 기반 3D game testing.
- **우리에게 의미**: single-agent 한계를 넘는 확장 방향으로 유용.
- **링크**:
  - Abstract: https://arxiv.org/abs/2502.14606
  - PDF: https://arxiv.org/pdf/2502.14606

### 16) Automated Bug Frame Retrieval from Gameplay Videos Using Vision-Language Models (2025)
- **핵심 포인트**: gameplay video를 대표 bug frame 하나로 압축해 triage를 빠르게 만듦.
- **우리에게 의미**: 직접적인 bug reproduction은 아니지만, QA workflow 전체 관점에서 관련성이 큼.
- **링크**:
  - Abstract: https://arxiv.org/abs/2508.04895

### 17) Leveraging LLM Agents for Automated Video Game Testing (TITAN) (2025)
- **핵심 포인트**:
  - state abstraction
  - action prioritization
  - long-horizon reasoning
  - LLM-based bug oracle
- **우리에게 의미**:
  - LLM agent를 실제 대규모 게임 QA에 넣는 최근 사례
  - 후속 related work 섹션에서 매우 강한 최신 비교축
- **링크**:
  - Abstract: https://arxiv.org/abs/2509.22170

### 18) SAGE: Semantic-Aware Gray-Box Game Regression Testing with Large Language Models (2025)
- **핵심 포인트**:
  - LLM-guided RL로 테스트 생성
  - semantic optimization으로 suite 축약
  - update log 기반 test prioritization
- **우리에게 의미**:
  - regression testing 관점에서 ours-lite의 “pre-execution selection/prioritization” 서사를 연결하기 좋음
- **링크**:
  - Abstract: https://arxiv.org/abs/2512.00560
  - PDF: https://arxiv.org/pdf/2512.00560

---

## 4. 우리 논문에 바로 써먹을 수 있는 서사 정리

### 4-1. Related Work 축 1: Bug report 기반 재현 자동화
- ReCDroid / ReCDroid+ : NLP + guided exploration 기반의 classic 계열
- AdbGPT / ReBL / TreeMind : LLM을 활용해 자연어 보고서 해석, planning, loop 강화
- LIBRO / BRT Agent : 코드/테스트 생성 관점의 bug reproduction test 계열
- BugCraft : 이를 게임(Minecraft) 환경으로 확장한 직접 비교 대상

### 4-2. Related Work 축 2: 게임 QA 자동화
- Inspector / CCPT / cMarlTest : 탐색 기반 게임 테스트
- WOB / perceptual bug detection / LSTM game bug detection : 버그 탐지 및 benchmark 관점
- TITAN / SAGE : 최근 LLM 기반 게임 QA 및 regression testing 계열

### 4-3. 우리가 차별화할 포인트
우리 연구는 다음 지점에서 포지셔닝 가능하다.

1. **BugCraft-style end-to-end reproduction baseline 위에 lightweight pre-execution trigger-filtering layer를 올린다.**
2. **전체 full execution을 무조건 돌리는 대신, report에서 trigger condition을 구조화 추출(CTSLite)하고 cheap probe로 먼저 확인한다.**
3. **목표는 성공률 자체만이 아니라 불필요한 expensive full execution을 줄이면서 reproduction opportunity 손실을 최소화하는 것이다.**
4. **즉, pure planner/executor 경쟁이 아니라, reproduction pipeline의 비용-기회 균형을 다루는 방향이다.**

---

## 5. 논문 작성용으로 바로 쓸 수 있는 정리 문장 초안

### 한국어 초안
기존 버그 재현 연구는 주로 모바일 앱이나 전통적 소프트웨어 환경에서 자연어 버그 리포트를 실행 가능한 테스트나 이벤트 시퀀스로 변환하는 데 집중해 왔다. 대표적으로 ReCDroid, ReCDroid+, AdbGPT, ReBL, TreeMind, LIBRO, 그리고 Google의 BRT Agent는 각각 NLP, RL, LLM prompting, feedback loop, planning, test generation, agentic code editing 등의 기법을 통해 bug reproduction을 자동화하였다. 반면 게임 QA 연구에서는 Inspector, CCPT, perceptual bug detection, cMarlTest, TITAN, SAGE와 같이 자동 탐색, 시각 기반 검출, RL, LLM agent, regression prioritization 등을 중심으로 발전해 왔다. BugCraft는 이러한 두 흐름을 Minecraft crash bug reproduction이라는 게임 환경으로 결합한 대표 사례이며, 본 연구는 그 위에 lightweight pre-execution trigger-filtering layer를 추가함으로써 불필요한 expensive execution을 줄이는 방향을 제안한다.

### 영어 초안
Prior work on bug reproduction has primarily focused on mobile apps and traditional software systems, where natural-language bug reports are transformed into executable tests or event sequences. Representative examples include ReCDroid, ReCDroid+, AdbGPT, ReBL, TreeMind, LIBRO, and Google's BRT Agent, which leverage NLP, RL, LLM prompting, feedback loops, planning, and test generation to automate bug reproduction. In parallel, game QA research has advanced through automated exploration, perceptual bug detection, RL-based testing, and more recently LLM-driven QA frameworks such as Inspector, CCPT, cMarlTest, TITAN, and SAGE. BugCraft serves as a key bridge between these two lines of work by addressing end-to-end crash bug reproduction in Minecraft. Building on this baseline, our work introduces a lightweight pre-execution trigger-filtering layer that aims to reduce unnecessary expensive executions while preserving reproduction opportunities.

---

## 6. 서버 GPT / 다른 LLM에게 학습시키기 좋은 추천 순서

### 1순위: 무조건 먼저 넣기
- BugCraft (2025)
- BRT Agent at Google (2025)
- LIBRO (2022)
- ReBL (2024)
- AdbGPT (2023)

### 2순위: 우리 방법 정교화용
- AstroBR (2025)
- TreeMind (2025)
- ReCDroid / ReCDroid+ (2019/2022)

### 3순위: 게임 QA 문맥 넓히기
- Inspector (2022)
- CCPT (2022)
- cMarlTest (2025)
- TITAN (2025)
- SAGE (2025)
- Automated Bug Frame Retrieval (2025)
- Learning to Identify Perceptual Bugs in 3D Video Games (2022)

---

## 7. 지금 당장 읽을 우선순위 (시간 없을 때)

### 3편만 본다면
1. BugCraft
2. BRT Agent at Google
3. ReBL

### 5편만 본다면
1. BugCraft
2. BRT Agent at Google
3. LIBRO
4. ReBL
5. TITAN

### 8편만 본다면
1. BugCraft
2. BRT Agent at Google
3. LIBRO
4. ReBL
5. AdbGPT
6. AstroBR
7. Inspector
8. TITAN

---

## 8. 우리 실험 설계에 직접 연결되는 체크포인트

### extractor 관련
- BugCraft: step synthesis 평가 방식
- AstroBR: structured extraction / annotation 평가 방식
- AdbGPT / ReBL: prompt 설계와 whole-report 활용 방식

### planning/search 관련
- TreeMind: LLM + search 결합
- CCPT / cMarlTest: target-aware exploration과 multi-agent testing

### efficiency / selection / downstream value 관련
- BRT Agent: reproduction artifact의 downstream repair 가치
- SAGE: semantic prioritization / selection
- Automated Bug Frame Retrieval: QA cost reduction 관점

---

## 9. 마지막 요약

우리 논문의 직접 계보는 다음처럼 잡는 것이 가장 자연스럽다.

- **버그 리포트 기반 재현 자동화 계열**: ReCDroid → ReCDroid+ → AdbGPT / ReBL / TreeMind / LIBRO / BRT Agent
- **게임 QA 자동화 계열**: Inspector / CCPT / perceptual bug detection / cMarlTest / TITAN / SAGE
- **우리의 직접 baseline**: BugCraft
- **우리의 차별점**: BugCraft-style end-to-end executor 앞단에 CTSLite 기반 lightweight trigger-filtering / probe / conservative pruning 레이어 추가

