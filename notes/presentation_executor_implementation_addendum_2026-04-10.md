# 발표 보강 메모: 실행기 구현 설명

Date: 2026-04-10 KST

## 핵심 한 줄

우리 실행기는 강화학습 컨트롤러가 아니고, Minecraft 내부 API를 직접 호출하는 구조도 아니다.  
액션 모델이 만든 구조화된 action DSL을 로컬 매크로 API로 보내고, 그 매크로 API가 Windows 키보드/마우스 입력 이벤트로 바꿔 Minecraft 창에 전달한다.

## 교수 질문에 바로 답하는 버전

### 액션 모델이 마인크래프트에 어떻게 입력하나요?

`모델이 직접 입력하지 않습니다. 모델은 thought와 command_list를 만들고, 실행기(executor)가 이를 실제 조작으로 바꿔서 Minecraft에 넣습니다.`

### Minecraft API를 직접 쓰나요?

`아니요. Minecraft plugin API를 직접 호출하는 구조가 아니라, 로컬 매크로 API를 통해 Windows 입력 이벤트를 발생시키는 방식입니다.`

### API 호출이 있나요?

`네. action_model/utils.py의 send_commands_to_macro(...)가 http://localhost:8500/execute 로 command list를 POST합니다.`

### 그 다음엔 무슨 일이 일어나나요?

`로컬 FastAPI 매크로 서버가 그 명령을 받아서 pyautogui, keyboard, win32gui/win32api 같은 Windows 입력/창 제어 라이브러리로 실제 클릭, 키 입력, slash command 입력을 수행합니다.`

### 강화학습 컨트롤러인가요?

`아니요. 강화학습 컨트롤러가 아니라, 구조화된 명령을 받아 실제 OS 수준 입력으로 변환하는 실행기입니다.`

## 실제 흐름

1. 액션 모델이 `thought + command_list`를 생성한다.
2. `command_list`에는 `click_place(index)`, `press(key, duration)`, `wait(seconds)`, `command("/...")` 같은 action DSL이 들어간다.
3. 실행기에서 `click_place(index)`는 annotation bbox 중심 좌표를 이용한 `click(x, y)` 명령으로 변환된다.
4. 변환된 명령 리스트를 `http://localhost:8500/execute` 로 보낸다.
5. 로컬 매크로 API가 Minecraft 창을 foreground로 맞추고, Windows 키보드/마우스 이벤트를 이용해 실제 입력을 수행한다.

## 예시

### `click_place(11)`

- annotated screenshot에서 11번 bbox를 찾는다
- bbox 중심 좌표를 계산한다
- 실제 마우스 이동 + 클릭으로 실행한다

### `press("w", 1.0)`

- Windows 키보드 이벤트로 W 키를 1초 동안 누른다

### `command("/gamemode creative")`

- Minecraft 창을 foreground로 맞춘다
- 채팅창을 연다
- 문자열 `/gamemode creative`를 입력한다
- 엔터를 눌러 slash command를 실행한다

## 코드 기준 설명

### 1. 액션 모델 출력 정리

- [action_model/action_model_agent.py](C:/bugcraft/bugcraft/action_model/action_model_agent.py)
- action model 출력을 실행 직전 macro command로 정리한다
- annotation index를 실제 클릭 좌표로 변환한다

### 2. 로컬 매크로 API 호출

- [action_model/utils.py](C:/bugcraft/bugcraft/action_model/utils.py)
- `send_commands_to_macro(...)`
- `http://localhost:8500/execute` 로 command list를 POST한다

### 3. 실제 Windows 입력 수행

- [action_model/macro_api.py](C:/bugcraft/bugcraft/action_model/macro_api.py)
- FastAPI 기반 로컬 매크로 서버
- `pyautogui`, `keyboard`, `win32gui`, `win32api`, `win32process` 사용
- foreground 보장, 클릭, 키 입력, 채팅 명령 실행 담당

## 발표용 최종 문장

`Our executor does not directly call a Minecraft plugin API. Instead, the action model outputs a structured action DSL, which is sent to a local macro service and converted into OS-level mouse, keyboard, and slash-command inputs for the Minecraft window.`
