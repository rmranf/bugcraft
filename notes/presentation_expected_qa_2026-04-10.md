# 발표 예상 질문 / 답변 정리

Date: 2026-04-10 KST

## 1. 주제 / 연구 가치

| 예상 질문 | 짧은 답변 |
|---|---|
| 이 연구를 한 줄로 말하면 뭐냐? | `Minecraft crash bug reproduction에서 실패를 root cause 단위로 재분석하고, 그 원인에 맞는 단계적 LLM 튜닝 파이프라인을 제안하는 연구입니다.` |
| 왜 이게 연구 가치가 있냐? | `게임 crash bug 재현은 여전히 수작업 의존도가 높고, 특히 자연어 bug report와 실제 게임 실행을 연결하는 자동화는 아직 어렵기 때문입니다.` |
| 그냥 버그 자동화 스크립트 만든 거랑 뭐가 다르냐? | `단순 스크립트가 아니라, 자연어 bug report를 읽고 재현 절차를 만들고, 실행하고, 실패를 다시 학습 데이터로 환원하는 closed-loop QA 시스템이라는 점이 다릅니다.` |
| 기존 BugCraft와 비교해 새로움이 뭐냐? | `BugCraft가 end-to-end 기준선을 제시했다면, 우리는 failure를 contract, command-semantic, behavior로 재분해하고 그에 맞는 단계적 튜닝 전략을 추가했습니다.` |
| 왜 성공률보다 실패 분석을 강조하냐? | `현재 단계에서는 무엇이 진짜 병목인지 분리하는 것이 더 중요하기 때문입니다. 성공률만 보면 behavior와 command-semantic을 구분할 수 없습니다.` |

## 2. 기본 개념

| 예상 질문 | 짧은 답변 |
|---|---|
| crash bug가 정확히 뭐냐? | `게임이 비정상 종료되거나, 연결이 끊기거나, 더 이상 정상 진행이 불가능한 상태로 이어지는 버그입니다.` |
| QA가 여기서 무슨 뜻이냐? | `bug report를 읽고 재현 절차를 만들고 실행하고 실패를 분석하는 품질 검증 과정 전체를 뜻합니다.` |
| 왜 Minecraft를 쓰냐? | `Minecraft는 bug report, 명령, UI, 월드 상태, 엔티티 상호작용이 모두 섞여 있어서 crash bug reproduction을 연구하기 좋은 샌드박스 환경이기 때문입니다.` |

## 3. 파이프라인 구조

| 예상 질문 | 짧은 답변 |
|---|---|
| 시스템 구조를 한 문장으로 설명해봐라 | `bug report를 구조화된 step으로 바꾸고, 현재 화면을 보며 action을 생성하고, Minecraft에서 실행한 뒤, 실패 로그를 다시 학습 데이터로 환원하는 구조입니다.` |
| 주요 모듈은 뭐가 있냐? | `post processor, step synthesizer, action model, execution agent, QA analyzer, feedback/retraining 모듈이 있습니다.` |
| step_synth와 action_model은 왜 나눴냐? | `step_synth는 계획 생성, action_model은 현재 화면에서의 다음 명령 생성이라 역할이 다르기 때문입니다.` |
| 현재 병목은 어느 모듈이냐? | `현재는 step_synth보다 action_model, 더 정확히는 action_model의 command-semantic generation이 병목입니다.` |
| 우리 구현이 그림과 완전히 똑같냐? | `논리 구조는 같지만, 구현은 일부 모듈이 코드 레벨에서 더 결합되어 있습니다.` |

## 4. 버그 리포트 / 후처리

| 예상 질문 | 짧은 답변 |
|---|---|
| 원본 입력은 정확히 뭐냐? | `Mojang JIRA 형식의 issue.json과 스크린샷, 동영상, world zip 같은 첨부파일입니다.` |
| issue.json에서 실제로 뭘 쓰냐? | `summary, description, versions, attachment, comments를 주로 씁니다.` |
| 후처리기는 무슨 일을 하냐? | `bug_report_text를 만들고, world/datapack을 찾고, trigger candidate를 추출하고, step cluster를 생성합니다.` |
| trigger candidate는 뭐냐? | `bug report에서 추출한 entities, items, ui_states, environment_states, actions 같은 실행 단서입니다.` |
| 왜 정규화(normalization)가 필요하냐? | `같은 의미의 표현을 표준화해야 모델 입력과 분석 결과가 일관되기 때문입니다. 예를 들어 inventory is open -> inventory_open으로 바꿉니다.` |

## 5. 데이터

| 예상 질문 | 짧은 답변 |
|---|---|
| 실험 데이터는 뭘 쓰냐? | `clean reproducible bug set 82개를 사용합니다.` |
| split은 어떻게 했냐? | `bug-level disjoint split으로 train 52, dev 15, test 15로 나눴습니다.` |
| 왜 bug-level split이 중요하냐? | `같은 bug의 step이 train과 test에 같이 들어가면 일반화가 아니라 재암기에 가까워지기 때문입니다.` |
| clean 82라는 게 뭐냐? | `재현 가능한 bug만 남기고 세션 오염 같은 비비교 사례를 제거한 clean subset입니다.` |
| 성공/실패 분포는 어땠냐? | `초기 clean 82 실행에서는 success 1, failure 81이었고, 겉보기 종료 코드는 iteration_limit_exceeded가 가장 많았습니다.` |

## 6. 왜 behavior가 아니라 command-semantic이 먼저냐

| 예상 질문 | 짧은 답변 |
|---|---|
| iteration_limit_exceeded가 많으면 그냥 behavior 문제 아닌가? | `겉보기 종료 코드는 loop지만, root cause를 다시 보면 대부분 invalid command signal을 동반합니다.` |
| 근거가 있냐? | `재분석 결과 iteration_limit_exceeded 55건 중 53건이 command-semantic loop로 분류됐습니다.` |
| command-semantic loop가 뭐냐? | `명령을 틀리게 생성하고, 그 실패 메시지를 보고도 같은 command family를 반복하는 루프입니다.` |
| 그럼 순수 behavior loop는 거의 없다는 거냐? | `현재 clean 82 재분석 기준으로는 순수 behavior loop는 2건 수준이었습니다.` |
| 왜 이게 중요하냐? | `behavior tuning을 먼저 하면 증상만 건드리고, command-semantic을 먼저 줄여야 residual behavior를 깨끗하게 볼 수 있기 때문입니다.` |

## 7. 1차 학습: Contract-First

| 예상 질문 | 짧은 답변 |
|---|---|
| 1차 학습 목적은 뭐냐? | `모델이 thought/action/judgment/reflection을 실행기가 읽을 수 있는 구조로 안정적으로 출력하게 만드는 것입니다.` |
| 1차 학습 데이터는 뭐냐? | `positive 747개와 training-ready gold 10개를 사용했고, canonical 757, mixed goldx10 847 샘플을 만들었습니다.` |
| 1차 학습에서 입력은 뭐냐? | `bug context, 현재 step cluster, trajectory 요약, target type, DSL schema가 들어갑니다.` |
| 1차 학습에서 출력은 뭐냐? | `thought_action, judgment, reflection 중 하나의 exact structured target입니다.` |
| 왜 step_cluster는 1차에서 뺐냐? | `1차 목표가 구조 안정화이고, step_cluster는 heterogeneity가 커서 먼저 섞으면 오히려 노이즈가 늘기 때문입니다.` |

## 8. 2차 학습: Command-Semantic

| 예상 질문 | 짧은 답변 |
|---|---|
| 2차 학습 목적은 뭐냐? | `invalid command 감소, command family confusion 감소, command-semantic loop 감소입니다.` |
| 2차 데이터는 뭐냐? | `positive command examples 452개, failure queue 70개, training-ready gold 27개를 사용했습니다.` |
| 어떤 command family가 많았냐? | `gamemode 21, give 12, tp 7, summon 4, setblock 1 순이었습니다.` |
| 2차 입력은 뭐냐? | `현재 상태, 최근 trajectory, 잘못된 명령, 오류 메시지, command family, bug/step 문맥입니다.` |
| 2차 출력은 뭐냐? | `그 상황에서 실제로 맞는 gold command 또는 command_list입니다.` |

## 9. 정답값(gold) / 레이블(label)

| 예상 질문 | 짧은 답변 |
|---|---|
| 정답값은 어디서 왔냐? | `기존 실행 로그에서 잘 수행된 positive output과, 실패 로그를 보고 사람이 고친 gold label에서 왔습니다.` |
| label이 정확히 뭐냐? | `이 입력에서는 모델이 이런 출력을 내야 한다고 데이터셋에 저장한 정답 답안입니다.` |
| gold와 label은 같은 거냐? | `거의 같은 뜻이지만, gold는 사람이 검수한 신뢰 가능한 정답이라는 의미가 더 강합니다.` |
| wiki는 어디에 쓰냐? | `Minecraft Wiki는 command semantics와 version-specific syntax의 정답 기준으로 쓰고, 로그는 실제 실패 상황 문맥으로 씁니다.` |
| 쉽게 말하면? | `실험 로그가 문제지라면, wiki는 정답지 역할을 합니다.` |

## 10. 학습 방식

| 예상 질문 | 짧은 답변 |
|---|---|
| full finetuning이냐 LoRA냐? | `LoRA/QLoRA를 사용했습니다.` |
| 왜 QLoRA를 썼냐? | `9B 모델을 비교적 적은 자원으로 빠르게 적응시키기 위해서입니다.` |
| base model은 뭐냐? | `Qwen3.5-9B입니다.` |
| 모델 전체를 다시 학습한 거냐? | `아니고, base model 위에 adapter만 학습했습니다.` |
| 주요 학습 설정은? | `max length 2048, epoch 1, lr 2e-4, batch 1, grad accumulation 8, LoRA r 16, alpha 32, dropout 0.05입니다.` |

## 11. 테스트 시 입력 / 출력

| 예상 질문 | 짧은 답변 |
|---|---|
| 테스트 시 모델 입력은 뭐냐? | `현재 step, 현재 화면 스크린샷, annotation/OCR 결과, 최근 trajectory입니다.` |
| 테스트 시 출력은 뭐냐? | `thought + command_list 또는 judgment/reflection입니다.` |
| 출력이 바로 실행되냐? | `네. command_list는 execution agent가 받아 실제 키 입력, 마우스 클릭, slash command로 실행합니다.` |
| 결과는 어떻게 남냐? | `raw action log, per-bug json, summary.csv로 남습니다.` |
| 최종 분석은 뭘 보냐? | `failure code, loop diagnostics, invalid command family, root cause audit를 봅니다.` |

## 12. 프롬프트

| 예상 질문 | 짧은 답변 |
|---|---|
| 프롬프트도 설계했냐? | `네. step_synth prompt, action_model prompt, contract prompt로 역할이 나뉩니다.` |
| step_synth prompt 역할은? | `bug report를 재현 가능한 step cluster로 바꾸는 역할입니다.` |
| action_model prompt 역할은? | `현재 화면과 step을 보고 다음 action/command를 생성하는 역할입니다.` |
| contract prompt 역할은? | `click_place, press, wait, command 같은 DSL 규칙을 지키게 하는 역할입니다.` |
| 프롬프트 전문을 외워야 하냐? | `전문보다, 어떤 정보를 넣고 어떤 출력 형식을 강제하는지 설명할 수 있어야 합니다.` |

## 13. LLM을 쓰는 이유 / RL과 비교

| 예상 질문 | 짧은 답변 |
|---|---|
| 왜 강화학습이 아니라 LLM이냐? | `이 문제는 단순 제어보다 bug report 같은 긴 자연어 이해와 계획 생성이 더 중요하기 때문입니다.` |
| RL로 하면 안 되냐? | `가능성은 있지만, 보상 설계가 어렵고 샘플 비용이 크며, 긴 bug report 문맥을 직접 다루기 어렵습니다.` |
| LLM의 장점은? | `자연어 bug report를 이해하고, 계획과 명령 생성을 한 모델에서 연결할 수 있습니다.` |
| 그럼 RL은 필요 없냐? | `아니고, 현재 단계에서는 LLM-first가 더 적합하다는 뜻입니다.` |

## 14. 실험 순서

| 예상 질문 | 짧은 답변 |
|---|---|
| 실험은 어떤 순서로 하냐? | `offline eval -> online dev subset -> dev 15 -> test 15 -> clean 82 rerun 순서입니다.` |
| 왜 바로 full run 안 하냐? | `원인 분리를 위해 먼저 contract와 command-semantic이 실제로 줄어드는지 작은 집합에서 확인해야 하기 때문입니다.` |
| offline eval은 뭘 보냐? | `raw parse success, post-validation valid, invalid command rate, family별 failure count를 봅니다.` |
| online eval은 뭘 보냐? | `실제로 Minecraft에서 invalid command와 family confusion이 줄었는지 확인합니다.` |

## 15. 현재 상태 / 한계

| 예상 질문 | 짧은 답변 |
|---|---|
| 지금까지 학습은 끝났냐? | `1차 contract-first와 2차 command-semantic 학습은 모두 끝났습니다.` |
| 그럼 왜 바로 결과를 못 보냐? | `현재 마지막 병목은 모델이 아니라 실험 PC에서 서버 endpoint로 들어가는 외부 네트워크 경로입니다.` |
| 서버 문제냐? | `서버 앱 자체는 정상이고, 실험 PC 기준 TCP 경로가 막혀 있는 상태입니다.` |
| 이 한계가 연구 전체를 깨냐? | `아니고, 현재는 온라인 재평가를 막는 운영/네트워크 병목입니다. 연구 설계, 데이터, 학습 단계와는 분리되는 이슈입니다.` |

## 16. 제일 공격받기 쉬운 질문 5개

| 예상 질문 | 추천 답변 |
|---|---|
| 니가 만든 게 정확히 뭐냐? | `bug report부터 Minecraft 실행, 실패 분석, 재학습까지 연결한 closed-loop QA reproduction pipeline과, 그 안에서 local model을 단계적으로 정렬하는 튜닝 프로토콜입니다.` |
| 왜 behavior보다 command-semantic이 먼저냐? | `root cause 재분석 결과 iteration_limit_exceeded 55건 중 53건이 command error signal을 동반했기 때문입니다.` |
| 데이터에 뭘 학습시키는지 구체적으로 말해봐 | `1차는 thought/action/judgment/reflection의 실행 계약을, 2차는 잘못된 command와 오류 메시지, 정답 command를 짝지은 command-semantic correction을 학습시킵니다.` |
| 테스트 때 입력과 출력은 뭐냐? | `입력은 현재 step, 화면, annotation/OCR, trajectory이고, 출력은 thought + command_list 또는 judgment/reflection입니다.` |
| BugCraft 대비 뭐가 새롭냐? | `실패를 root cause 단위로 재분석하고, contract-first와 command-semantic-first라는 단계적 튜닝 전략을 설계한 점입니다.` |

## 17. 발표 마지막 문장

`우리의 핵심 기여는 단순 성공률 숫자가 아니라, Minecraft crash bug reproduction 실패를 원인 중심으로 다시 분해하고, 그 원인에 맞는 단계적 학습 루프를 설계한 것이다.`

## 18. 실행기 / 매크로 API

| 예상 질문 | 추천 답변 |
|---|---|
| 액션 모델이 마인크래프트에 어떻게 입력하나요? | `모델이 직접 Minecraft API를 호출하는 것이 아니라, thought와 command_list를 생성하면 실행기(executor)가 이를 실제 조작으로 바꿔 넣습니다.` |
| 실행기는 강화학습 컨트롤러인가요? | `아니요. 강화학습 컨트롤러가 아니라, 구조화된 명령을 받아 OS 수준 입력으로 변환하는 실행기입니다.` |
| Minecraft 내부 API를 쓰나요? | `아니요. Minecraft plugin API를 직접 쓰는 것이 아니라, 로컬 매크로 API를 통해 Windows 입력 이벤트를 발생시키는 방식입니다.` |
| 구체적으로 어떤 흐름인가요? | `액션 모델이 click_place, press, wait, command 같은 DSL 명령을 출력하면, 실행기가 이를 좌표 클릭, 키보드 입력, slash command 입력으로 변환해 Minecraft 창에 전달합니다.` |
| 중간에 API 호출이 있나요? | `네. action_model/utils.py에서 command_list를 http://localhost:8500/execute 로 보내고, action_model/macro_api.py의 로컬 FastAPI 서버가 이를 받아 실제 입력을 수행합니다.` |
| click_place는 어떻게 실행되나요? | `click_place(index)는 annotated screenshot의 bbox를 이용해 중심 좌표 click(x, y)로 변환된 뒤 실행됩니다.` |
| command("/gamemode creative")는 어떻게 실행되나요? | `매크로 API가 Minecraft 창을 foreground로 맞춘 뒤, 채팅을 열고 문자열을 입력하고 엔터를 눌러 slash command를 실행합니다.` |
| 어떤 라이브러리를 쓰나요? | `로컬 매크로 서버는 FastAPI로 구현했고, 실제 입력은 pyautogui, keyboard, win32gui/win32api 같은 Windows 입력/창 제어 라이브러리를 사용합니다.` |
| 한 문장으로 설명하면? | `우리 실행기는 LLM이 만든 구조화된 action DSL을 로컬 매크로 API를 거쳐 Windows 키보드·마우스 이벤트로 바꾸어 Minecraft에 전달하는 구조입니다.` |
