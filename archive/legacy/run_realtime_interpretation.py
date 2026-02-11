import os
import time
import queue
import threading
import sounddevice as sd
import soundfile as sf
import io
import numpy as np
from openai import OpenAI
from deepgram import (
    DeepgramClient,
    DeepgramClientOptions,
    LiveTranscriptionEvents,
    LiveOptions,
    Microphone,
)
from elevenlabs.client import ElevenLabs
from elevenlabs import VoiceSettings

# === [설정 영역] ===

# 1. Deepgram API 키
DEEPGRAM_API_KEY = "YOUR_DEEPGRAM_API_KEY"

# 2. OpenAI API 키
OPENAI_API_KEY = "YOUR_OPENAI_API_KEY"
# Gemini API 설정 (선택적)
GEMINI_API_KEY = "YOUR_GEMINI_API_KEY"

# 3. ElevenLabs 설정 (속도 최적화)
ELEVENLABS_API_KEY = "YOUR_ELEVENLABS_API_KEY"
VOICE_ID = "21m00Tcm4TlvDq8ikWAM"          # Default Voice (Rachel) - 권한 문제로 임시 사용
TTS_MODEL_ID = "eleven_flash_v2_5"            # 가장 빠른 모델 (75ms)

# 4. 버퍼링 설정 (New)
# 몇 문장 뒤에 재생할지 설정 (N+k 문장이 확정되어야 N번째 문장 재생)
# 예: 1이면 다음 문장(N+1) 확정 시 재생, 2면 그 다음 문장(N+2) 확정 시 재생 
PLAYBACK_BUFFER_SIZE = 2 

# 4. STT 모델 설정
STT_MODEL = "nova-3"
STT_LANGUAGE = "ko-KR"

# 5. 번역 설정
TRANSLATION_ENABLED = True
TARGET_LANGUAGE = "Japanese"

# ===================

# 전역 큐 (파이프라인)
text_queue = queue.Queue()   # STT → TTS Worker
audio_queue = queue.Queue(maxsize=5)  # TTS → Playback Worker (최대 5개 버퍼)

# 전역 클라이언트
openai_client = None
elevenlabs_client = None

# 전역 타임스탬프 (E2E 레이턴시 측정)
last_stt_time = None
first_playback_time = None
stt_sentence_count = 0
last_stt_update = None  # 마지막 STT 업데이트 시간 (침묵 감지용)
is_user_speaking = False  # 사용자가 현재 말하고 있는지 여부


def initialize_openai_client():
    """OpenAI 클라이언트 초기화"""
    global openai_client
    if not OPENAI_API_KEY:
        return False
    try:
        openai_client = OpenAI(api_key=OPENAI_API_KEY)
        print(">>> ✅ OpenAI 클라이언트 초기화 완료")
        return True
    except Exception as e:
        print(f">>> ❌ OpenAI 초기화 실패: {e}")
        return False


def initialize_elevenlabs_client():
    """ElevenLabs 클라이언트 초기화"""
    global elevenlabs_client
    if not ELEVENLABS_API_KEY or ELEVENLABS_API_KEY == "YOUR_ELEVENLABS_API_KEY":
        print(">>> ❌ ElevenLabs API 키가 설정되지 않았습니다.")
        return False
        
    try:
        elevenlabs_client = ElevenLabs(api_key=ELEVENLABS_API_KEY)
        # 간단한 테스트 호출 (User 정보 확인)
        user = elevenlabs_client.user.get()
        print(f">>> ✅ ElevenLabs 연결 성공! (Credit 잔액: {user.subscription.character_count}/{user.subscription.character_limit})")
        return True
    except Exception as e:
        print(f">>> ❌ ElevenLabs 초기화 실패: {e}")
        return False


    # OpenAI API 설정
    if not openai_client:
        try:
             # OpenAI Client가 상단에서 초기화되지 않았을 경우를 대비 (하지만 상단에서 초기화됨)
             pass
        except: pass


if GEMINI_API_KEY:
    import google.generativeai as genai
    genai.configure(api_key=GEMINI_API_KEY)
    gemini_model = genai.GenerativeModel('gemini-2.5-flash')

def translate_and_refine_text(text):
    """
    LLM을 사용하여 한국어 텍스트를 정제하고 일본어로 번역합니다.
    (우선순위: Gemini -> OpenAI)
    """
    if not TRANSLATION_ENABLED:
        return text, 0
    
    try:
        start_time = time.time()
        
        # 프롬프트: 정제된 원문과 번역문을 모두 요청
        system_prompt = f"""
        You are a simultaneous interpreter. The input is a transcript from a Speech-to-Text system, so it may contain recognition errors.
        1. Correct STT errors or typos based on the context, but strictly maintain the original meaning and tone. Do not over-interpret or paraphrase excessively.
        2. Translate the refined text into natural spoken {TARGET_LANGUAGE}.
        
        Output format:
        Refined: [Refined Korean Text]
        Translation: [Translated Text]
        """
        
        raw_content = ""
        
        # === [Option 1: Google Gemini (Preferred)] ===
        if GEMINI_API_KEY:
            try:
                gemini_prompt = f"{system_prompt}\n\nInput: {text}"
                response = gemini_model.generate_content(gemini_prompt)
                raw_content = response.text.strip()
            except Exception as e:
                print(f"⚠️ Gemini 오류 (OpenAI로 대체): {e}")
                # Fallback to OpenAI
                pass
        
        # === [Option 2: OpenAI GPT-4o-mini (Fallback)] ===
        if not raw_content:
            if not openai_client:
                return text, 0 # Both failed
                
            response = openai_client.chat.completions.create(
                model="gpt-4o-mini",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": text}
                ],
                temperature=0.3,
                max_tokens=200,
            )
            raw_content = response.choices[0].message.content.strip()
        
        
        translation_time = time.time() - start_time
        # raw_content는 이미 위에서 할당됨

        
        # 결과 파싱
        refined_text = text # 기본값
        translated_text = raw_content # 기본값
        
        lines = raw_content.split('\n')
        for line in lines:
            if line.startswith("Refined:"):
                refined_text = line.replace("Refined:", "").strip()
            elif line.startswith("Translation:"):
                translated_text = line.replace("Translation:", "").strip()
        
        # 로깅
        print(f"✨ 정제된 원문: {refined_text}")
        print(f"🌐 번역 결과: {translated_text}")
        print(f"⏱️ LLM 처리 시간: {translation_time:.2f}s")
        
        return translated_text, translation_time
        
    except Exception as e:
        print(f"❌ 번역 오류: {e}")
        return text, 0


def generate_tts_elevenlabs(text):
    """ElevenLabs API로 초고속 TTS 생성"""
    if not elevenlabs_client:
        return None, None
        
    try:
        # 오디오 생성 (MP3 스트림)
        # client.generate() -> client.text_to_speech.convert() 로 변경됨 (v3)
        audio_generator = elevenlabs_client.text_to_speech.convert(
            text=text,
            voice_id=VOICE_ID,
            model_id=TTS_MODEL_ID,
            voice_settings=VoiceSettings(
                stability=0.5,       # 낮을수록 감정 풍부/불안정
                similarity_boost=0.8 # 높을수록 원래 목소리와 유사
            )
        )
        
        # Generator → Bytes 결합
        audio_bytes = b"".join(audio_generator)
        
        # Bytes → Numpy Array (sounddevice용)
        import io
        audio_data, sr = sf.read(io.BytesIO(audio_bytes))
        
        return audio_data, sr
        
    except Exception as e:
        print(f"❌ ElevenLabs TTS 오류: {e}")
        return None, None


def tts_worker():
    """TTS 워커 스레드 - 텍스트를 번역하고 ElevenLabs TTS 생성"""
    print(">>> 🎵 TTS 워커 스레드 (ElevenLabs) 시작")
    
    # 클라이언트 초기화
    if TRANSLATION_ENABLED: initialize_openai_client()
    if not initialize_elevenlabs_client():
        print(">>> ⚠️ ElevenLabs 초기화 실패. TTS가 작동하지 않을 수 있습니다.")
    
    print(">>> 🎤 준비 완료! STT 결과를 기다리는 중...\n")
    
    while True:
        try:
            item = text_queue.get()
            if item is None:
                text_queue.task_done()
                break
            
            # 튜플 (text, id) 분리
            if isinstance(item, tuple):
                original_text, sentence_id = item
            else:
                original_text, sentence_id = item, 0
            
            # === [1단계: 텍스트 번역/정제] ===
            # lang_code = "Japanese" # 목표 언어 (Global 변수 사용)
            translated_text, translation_time = translate_and_refine_text(original_text)
            
            # === [2단계: ElevenLabs TTS 생성] ===
            tts_start = time.time()
            print(f"🔊 TTS 생성 요청 #{sentence_id}: '{translated_text}'")
            
            audio_data, sr = generate_tts_elevenlabs(translated_text)
            
            tts_time = time.time() - tts_start
            
            if audio_data is not None:
                print(f"✅ TTS 생성 완료 #{sentence_id} ({tts_time:.2f}s, 모델: {TTS_MODEL_ID})")
                
                # 오디오 큐에 추가 (메타데이터 포함)
                audio_item = {
                    "audio": audio_data,
                    "sr": sr,
                    "text": translated_text,
                    "id": sentence_id,  # 재생 순서 제어용 ID
                    'original': original_text,
                    'trans_time': translation_time,
                    'tts_time': tts_time,
                    'created_at': time.time()
                }
                audio_queue.put(audio_item)
                print(f"📦 오디오 큐에 추가 (대기 중: {audio_queue.qsize()})\n")
            else:
                print("❌ TTS 생성 실패 (데이터 없음)")
                
            text_queue.task_done()
            
        except queue.Empty:
            continue
        except KeyboardInterrupt:
            break
        except Exception as e:
            print(f"❌ 워커 오류: {e}")
            try: text_queue.task_done()
            except: pass


# 전역 상태 변수
is_playing_sequence = False  # 현재 재생 시퀀스가 진행 중인지 (물꼬가 터졌는지)

def playback_worker():
    """오디오 재생 워커 (Latch Logic 적용)"""
    global is_playing_sequence
    print(">>> 🔊 재생 워커 스레드 시작")
    
    while True:
        try:
            # 1. 큐에서 아이템 가져오기
            item = audio_queue.get()
            if item is None:
                audio_queue.task_done()
                break
            
            # 메타데이터 추출
            audio_data = item['audio']
            sr = item['sr']
            text = item['text']
            sentence_id = item.get('id', 0)
            
            # === [재생 대기 로직 (Latch)] ===
            # 이미 물꼬가 터졌다면(is_playing_sequence=True), 대기 없이 즉시 재생 (프리패스)
            # 아직 안 터졌다면, 버퍼링 조건을 따짐
            
            if not is_playing_sequence:
                wait_start = time.time()
                SAFEGUARD_TIMEOUT = 10.0 
                
                while is_user_speaking and (stt_sentence_count < sentence_id + PLAYBACK_BUFFER_SIZE):
                    # 1. 발화 종료 감지 -> 물꼬 트기
                    if not is_user_speaking: 
                        print(f"🛑 발화 종료 감지 (Turn End) -> 시퀀스 시작! #{sentence_id}")
                        is_playing_sequence = True
                        break
                    
                    # 2. 버퍼 충족 감지 -> 물꼬 트기 (루프 조건에서 자동 탈출)
                    if stt_sentence_count >= sentence_id + PLAYBACK_BUFFER_SIZE:
                        print(f"✅ 버퍼 조건 충족 -> 시퀀스 시작! #{sentence_id}")
                        is_playing_sequence = True
                        break
                    
                    # 3. Safeguard
                    if time.time() - wait_start > SAFEGUARD_TIMEOUT:
                        print(f"⚠️ Safeguard 타임아웃 -> 강제 시퀀스 시작 #{sentence_id}")
                        is_playing_sequence = True
                        break
                        
                    time.sleep(0.05)
            else:
                print(f"⏩ 연속 재생 모드 (Free-pass) -> 즉시 재생 #{sentence_id}")

            # === [재생] ===
            print(f"\n{'='*60}")
            print(f"🎵 재생 시작 #{sentence_id}: {text}")
            
            play_start = time.time()
            sd.play(audio_data, sr)
            sd.wait()
            play_end = time.time()
            
            # 대기 시간 계산
            created_at = item.get('created_at', 0)
            wait_time = (play_start - created_at) if created_at > 0 else 0
            playback_time = play_end - play_start
            
            # 성능 로그
            trans_time = item.get('trans_time', 0)
            tts_time = item.get('tts_time', 0)
            total_time = trans_time + tts_time + playback_time
            
            print(f"\n📊 [파이프라인 성능]")
            print(f"   ├─ 번역: {trans_time:.2f}s")
            print(f"   ├─ TTS 생성: {tts_time:.2f}s")
            print(f"   ├─ 재생: {playback_time:.2f}s")
            print(f"   ├─ 대기: {wait_time:.2f}s")
            print(f"   └─ 총 소요: {total_time:.2f}s")
            print(f"{'='*60}")
            print("✅ 재생 완료")
            
            audio_queue.task_done()
            
            # (옵션) 큐가 완전히 비었고, 사용자도 말하지 않으면 시퀀스 리셋
            # 이렇게 하면 다음 턴에서 다시 버퍼링 로직이 작동함
            if audio_queue.empty() and not is_user_speaking:
                print("🔄 큐 비워짐 & 발화 종료 -> 시퀀스 종료 (리셋)")
                is_playing_sequence = False
            
        except Exception as e:
            print(f"❌ 재생 워커 오류: {e}")
            import traceback
            traceback.print_exc()


def main():
    """메인 함수 - STT 시작 및 TTS 워커 스레드 실행"""
    
    print("=" * 60)
    print("🌐 실시간 통역 시스템 시작 (파이프라인 모드)")
    if TRANSLATION_ENABLED:
        print(f"   번역 모드: 한국어 → {TARGET_LANGUAGE}")
    print("=" * 60)
    
    # 1. TTS 워커 스레드 시작 (생성만)
    tts_thread = threading.Thread(target=tts_worker, daemon=True)
    tts_thread.start()
    
    # 2. 재생 워커 스레드 시작 (재생만)
    playback_thread = threading.Thread(target=playback_worker, daemon=True)
    playback_thread.start()
    
    # TTS 모델 로딩 대기 (몇 초 소요 가능)
    print("\n>>> TTS 모델 로딩 중... 잠시만 기다려주세요...")
    time.sleep(3)  # 초기화 시간 확보
    
    try:
        # 2. Deepgram Client 설정
        config = DeepgramClientOptions(
            options={"keepalive": "true"}
        )
        deepgram = DeepgramClient(DEEPGRAM_API_KEY, config)
        
        # 3. WebSocket 연결 생성
        dg_connection = deepgram.listen.live.v("1")
        
        # === [이벤트 핸들러 정의] ===
        
# 전역 문장 카운터 (버퍼링 로직용)
        global stt_sentence_count, is_user_speaking
        stt_sentence_count = 0 
        is_user_speaking = False
        
        # === [STT Merge Logic Variables] ===
        global pending_transcript, last_merge_time
        pending_transcript = ""
        last_merge_time = 0
        STT_MERGE_TIMEOUT = 0.8  # 문장 병합 대기 시간 (초)

        def flush_pending_transcript():
            """대기 중인 STT 텍스트를 확정하고 큐에 전송"""
            global pending_transcript, stt_sentence_count, last_stt_time
            
            if pending_transcript:
                last_stt_time = time.time()
                stt_sentence_count += 1
                current_id = stt_sentence_count
                
                print(f"\n{'='*60}")
                print(f"✅ STT 확정 (Merged) #{current_id} [{time.strftime('%H:%M:%S')}]: {pending_transcript}")
                print(f"{'='*60}")
                
                text_queue.put((pending_transcript, current_id))
                pending_transcript = ""


        def stt_flush_worker():
            """STT 병합 대기 시간을 체크하여 자동 플러시하는 워커"""
            while True:
                if pending_transcript and (time.time() - last_merge_time > STT_MERGE_TIMEOUT):
                    # 타임아웃 발생 -> 강제 플러시
                    # print(f"⏳ Merge Timeout ({STT_MERGE_TIMEOUT}s) -> Flushing...")
                    flush_pending_transcript()
                time.sleep(0.1)

        # STT Flush 워커 시작
        flush_thread = threading.Thread(target=stt_flush_worker, daemon=True)
        flush_thread.start()


        def on_open(self, open, **kwargs):
            print(f"\n>>> 🟢 Deepgram 서버 연결 성공 ({STT_MODEL})")
            print(">>> 🎤 이제 말씀하시면 자동으로 번역됩니다! (Ctrl+C로 종료)\n")
        
        def on_message(self, result, **kwargs):
            """STT 결과 수신 핸들러 (Smart Merge 적용)"""
            global last_stt_time, stt_sentence_count, is_user_speaking, pending_transcript, last_merge_time
            
            sentence = result.channel.alternatives[0].transcript
            if len(sentence) == 0:
                return
            
            # 발화 감지됨 (텍스트가 있을 때만)
            is_user_speaking = True
            
            is_final = result.is_final
            
            if is_final:
                # 1. 문장 끝 패턴 확인 (. ? !)
                # Deepgram이 구두점을 잘 찍어주지만, 한국어의 경우 다를 수 있음.
                # 편의상 마지막 글자가 마침표 계열이면 "완전한 문장"으로 간주.
                is_complete_sentence = sentence.strip().endswith(('.', '?', '!'))
                
                if is_complete_sentence:
                    # 완전한 문장이면 -> (기존 대기 중인 것 + 현재 문장) 즉시 확정
                    full_text = (pending_transcript + " " + sentence).strip()
                    pending_transcript = "" # 리셋
                    
                    last_stt_time = time.time()
                    stt_sentence_count += 1
                    current_id = stt_sentence_count
                    
                    print(f"\n{'='*60}")
                    print(f"✅ STT 확정 (Direct) #{current_id} [{time.strftime('%H:%M:%S')}]: {full_text}")
                    print(f"{'='*60}")
                    text_queue.put((full_text, current_id))
                    
                else:
                    # 불완전해 보이면 -> 버퍼에 추가하고 대기
                    if pending_transcript:
                        pending_transcript += " " + sentence
                    else:
                        pending_transcript = sentence
                    
                    last_merge_time = time.time()
                    print(f"⏳ 문장 대기 중... [{pending_transcript}]")

            else:
                current_buffer = (pending_transcript + " " + sentence).strip()
                print(f"⏳ 인식 중... {current_buffer}", end="\r")
        
        def on_utterance_end(self, utterance_end, **kwargs):
            """발화 종료 감지 핸들러 (Deepgram 이벤트)"""
            global is_user_speaking
            print(f"\n\n🛑 [Deepgram] 발화 종료 감지 (UtteranceEnd) -> 재생 트리거")
            
            # 남아있는 버퍼 즉시 처리
            flush_pending_transcript()
            
            is_user_speaking = False
        
        def on_error(self, error, **kwargs):
            print(f"\n❌ Deepgram 에러: {error}")
        
        def on_close(self, close, **kwargs):
            print(f"\n>>> 🔴 Deepgram 연결 종료")
        
        # 핸들러 등록
        dg_connection.on(LiveTranscriptionEvents.Open, on_open)
        dg_connection.on(LiveTranscriptionEvents.Transcript, on_message)
        dg_connection.on(LiveTranscriptionEvents.UtteranceEnd, on_utterance_end)
        dg_connection.on(LiveTranscriptionEvents.Error, on_error)
        dg_connection.on(LiveTranscriptionEvents.Close, on_close)
        
        # 4. STT 옵션 설정
        options = LiveOptions(
            model=STT_MODEL,
            language=STT_LANGUAGE,
            smart_format=True,
            encoding="linear16",
            channels=1,
            sample_rate=16000,
            interim_results=True,
            vad_events=False,      # VAD 이벤트 비활성화 (단순화)
            endpointing=1200,       # 1200ms (문장 중간 끊김 방지)
            utterance_end_ms=2500, # 2.0초 침묵 시 발화 종료로 판단
            punctuate=True,
        )
        
        # 5. 연결 시작
        if dg_connection.start(options) is False:
            print(">>> ❌ Deepgram 연결 실패")
            return
        
        # 6. 마이크 입력 시작
        microphone = Microphone(dg_connection.send)
        microphone.start()
        
        # 7. 계속 실행 (Ctrl+C로 종료)
        print("\n>>> ⏸️  프로그램 실행 중... (Ctrl+C로 종료)")
        while True:
            time.sleep(1)
    
    except KeyboardInterrupt:
        print("\n\n>>> 🛑 종료 중...")
        
        # E2E 레이턴시 출력
        if last_stt_time and first_playback_time:
            e2e_latency = first_playback_time - last_stt_time
            print(f"\n📈 [E2E 레이턴시]")
            print(f"   마지막 STT 확정: {time.strftime('%H:%M:%S', time.localtime(last_stt_time))}.{int((last_stt_time % 1) * 1000):03d}")
            print(f"   첫 TTS 재생 시작: {time.strftime('%H:%M:%S', time.localtime(first_playback_time))}.{int((first_playback_time % 1) * 1000):03d}")
            print(f"   ➜ 총 대기 시간: {e2e_latency:.3f}초\n")
        
        # 마이크 종료
        try:
            microphone.finish()
        except:
            pass
        
        # Deepgram 연결 종료
        try:
            dg_connection.finish()
        except:
            pass
        
        # 워커들 종료 신호
        text_queue.put(None)    # TTS 워커 종료
        audio_queue.put(None)   # 재생 워커 종료
        
        # 워커 종료 대기
        time.sleep(0.5)
        
        print(">>> 👋 프로그램 종료 완료")
    
    except Exception as e:
        print(f">>> ❌ 치명적 오류: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    main()
