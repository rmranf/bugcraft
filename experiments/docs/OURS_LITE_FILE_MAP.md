# Ours-Lite File Map

이 문서는 정리된 실험 구조 기준으로 baseline / ours-lite / config / result 관련 파일을 빠르게 찾기 위한 안내서입니다.

## 1. 최상위 실행 진입점

### `run_baseline.py`
- 루트 호환용 wrapper
- 실제 구현은 `experiments/baseline/runner.py` 호출

### `run_ours_lite.py`
- 루트 호환용 wrapper
- 실제 구현은 `experiments/ours_lite/runner.py` 호출

## 2. baseline 관련 파일

### `experiments/baseline/runner.py`
- baseline 전용 실행기
- `backtrace -> step synthesis -> full execution` 유지
- baseline 결과를 `experiments/results/baseline/` 아래에 저장

## 3. ours-lite 관련 파일

### `experiments/ours_lite/pipeline.py`
- 전체 ours-lite 파이프라인 오케스트레이션
- extraction / probe / pruning / full run / logging 제어

### `experiments/ours_lite/baseline_bridge.py`
- 기존 baseline 코드와 ours-lite를 연결
- `backtrace(...)`
- `FileProcessor.analyze(...)`
- `ready_apis(...)`

### `experiments/ours_lite/trigger_extractor.py`
- bug report에서 trigger candidate 추출

### `experiments/ours_lite/probe_generator.py`
- candidate 기반 cheap probe 생성

### `experiments/ours_lite/probe_executor.py`
- cheap probe 실행 scaffold
- 이후 실제 Minecraft probe adapter 연결 지점

### `experiments/ours_lite/candidate_pruner.py`
- probe 결과 기반 full run 수행 여부 판단

### `experiments/ours_lite/llm_client.py`
- remote vLLM / local Ollama 공통 LLM client

### `experiments/ours_lite/schemas.py`
- dataclass 기반 공통 스키마 정의

### `experiments/ours_lite/logging_utils.py`
- JSON / CSV / logger 유틸

### `experiments/ours_lite/runner.py`
- ours-lite 전용 실행기

### `experiments/ours_lite/prompts/`
- LLM prompt 파일 저장 위치

### `experiments/ours_lite/utils/`
- JSON parsing / timeout 보조 유틸

## 4. 설정 파일

### `experiments/configs/config.yaml`
- 실험 설정의 기본 위치
- ablation 플래그
- LLM endpoint / model
- timeout / threshold / output 경로

### `experiments/ours_lite/config.py`
- `LiteConfig`
- `load_config(...)`

## 5. 결과 파일

### `experiments/results/`
- baseline / ours-lite 실행 결과 저장 루트
- per-bug JSON
- summary CSV

## 6. 테스트 파일

### `tests/test_candidate_pruner.py`
- pruning 규칙 테스트

### `tests/test_json_parser.py`
- JSON parser 테스트

### `tests/__init__.py`
- unittest 패키지 마커

## 7. 추천해서 보는 순서

1. `experiments/configs/config.yaml`
2. `run_ours_lite.py`
3. `experiments/ours_lite/runner.py`
4. `experiments/ours_lite/pipeline.py`
5. `experiments/ours_lite/baseline_bridge.py`
