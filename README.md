# Real-time Interpretation System

실시간 음성 통역 시스템 - Deepgram Nova-3 STT + OpenAI Translation + Qwen3 TTS

## 시스템 개요

마이크로 입력된 음성을 실시간으로 인식(STT)하고, OpenAI API를 통해 텍스트를 정제 및 일본어로 번역한 후, 다시 음성(TTS)으로 변환하여 재생하는 시스템입니다.

### 아키텍처

```
[마이크] → [Deepgram STT] → [OpenAI 번역] → [TTS Worker] → [Speaker]
```

- **STT Thread**: 메인 스레드에서 실시간 음성 인식 (한국어)
- **Translation**: OpenAI GPT-4o-mini로 텍스트 정제 및 일본어 번역
- **TTS Worker**: 백그라운드 스레드에서 음성 생성 및 재생 (일본어)
- **Queue**: 스레드 간 안전한 텍스트 전달

## 요구사항

### 하드웨어
- **GPU 필수** (TTS 모델 실행용, CUDA 지원)
- 마이크
- 스피커/헤드폰

### 소프트웨어
- Python 3.9+
- CUDA Toolkit (GPU 사용 시)

## 설치 방법

### 1. 의존성 설치

```bash
cd c:\Users\jwsong\itto-mvp\realtime_interpretation
pip install -r requirements.txt
```

### 2. Qwen3-TTS 모듈 설치

```bash
cd c:\Users\jwsong\itto-mvp\qwen3_tts_test\Qwen3-TTS
pip install -e .
```

### 3. 참조 음성 파일 준비

TTS가 사용할 목소리의 참조 음성 파일을 준비하세요:

1. 3-5초 분량의 깨끗한 녹음 파일 준비 (`.wav` 형식)
2. 파일 경로를 `run_realtime_interpretation.py`의 `REFERENCE_AUDIO_PATH`에 설정
3. 녹음 파일의 대본을 `REFERENCE_TEXT`에 정확히 입력

## 실행 방법

```bash
python run_realtime_interpretation.py
```

### 종료 방법

`Ctrl+C` 키를 눌러 종료합니다.

## 설정 변경

`run_realtime_interpretation.py` 파일 상단의 설정 영역에서 수정 가능:

```python
# STT 설정
DEEPGRAM_API_KEY = "your-api-key"
STT_MODEL = "nova-3"
STT_LANGUAGE = "ko-KR"

# OpenAI 번역 설정
OPENAI_API_KEY = "your-openai-api-key"  # ← 필수!
TRANSLATION_ENABLED = True  # False로 설정하면 번역 비활성화
TARGET_LANGUAGE = "Japanese"  # 또는 "English", "Chinese" 등

# TTS 설정
TTS_MODEL_ID = "Qwen/Qwen3-TTS-12Hz-1.7B-Base"
REFERENCE_AUDIO_PATH = r"C:\path\to\reference\voice.wav"
REFERENCE_TEXT = "참조 음성 파일의 정확한 대본"
```

### 번역 비활성화

번역 없이 원본 텍스트로만 TTS를 사용하려면:

```python
TRANSLATION_ENABLED = False
```

## 동작 흐름

1. **시작**: OpenAI 클라이언트 및 TTS 모델 로딩 (5-10초 소요)
2. **STT 활성화**: 마이크 입력 대기 (한국어)
3. **음성 인식**: 말하면 실시간으로 텍스트 변환
4. **확정 시**: 문장이 완성되면 번역 큐에 추가
5. **번역**: OpenAI가 텍스트 정제 및 일본어로 번역
6. **음성 생성**: TTS 워커가 자동으로 일본어 음성 생성
7. **재생**: 생성 완료 즉시 스피커로 재생

## 성능 최적화 팁

### 지연 시간 줄이기

- **GPU 사용**: CPU보다 5-10배 빠름
- **짧은 문장**: 긴 문장은 생성 시간 증가
- **모델 워밍업**: 최초 실행 시 캐싱 효과

### 메모리 절약

- TTS 모델만으로도 약 3-4GB GPU 메모리 사용
- 다른 GPU 프로그램 종료 권장

## 문제 해결

### "qwen_tts 모듈을 찾을 수 없습니다"

```bash
cd c:\Users\jwsong\itto-mvp\qwen3_tts_test\Qwen3-TTS
pip install -e .
```

### "CUDA out of memory"

- GPU 메모리 부족: 다른 프로그램 종료
- 또는 CPU 모드로 변경 (매우 느림):
  ```python
  device = "cpu"  # run_realtime_interpretation.py에서 수정
  ```

### "Deepgram 연결 실패"

- API 키 확인
- 인터넷 연결 확인
- 방화벽 설정 확인 (WebSocket 포트 개방)

### "마이크를 찾을 수 없습니다"

```bash
# 사용 가능한 오디오 장치 확인
python -c "import sounddevice as sd; print(sd.query_devices())"
```

## 예상 지연 시간

| 단계 | 소요 시간 |
|------|----------|
| STT 인식 | ~500ms |
| TTS 생성 (GPU) | 2-3초 |
| TTS 생성 (CPU) | 10-20초 |
| 오디오 재생 | 문장 길이에 비례 |

**총 지연**: GPU 사용 시 약 3-4초

## 향후 개선 방향

- [ ] 병렬 TTS 워커 (더 빠른 처리)
- [ ] 문장 분할 (긴 텍스트 최적화)
- [ ] 다국어 지원
- [ ] 웹 인터페이스
- [ ] 실시간 번역 기능 추가 (STT → 번역 → TTS)
