from elevenlabs.client import ElevenLabs
import os

# 설정
API_KEY = "sk_a7a79d8ec21ee62f1c0874caaed4576c0cb470adf2b708fa"
VOICE_PATH = r"C:\Users\jwsong\itto-mvp\qwen3_tts_test\voices\my_voice.wav"
VOICE_NAME = "Itto-MVP-User"

def setup_voice():
    if not os.path.exists(VOICE_PATH):
        print(f"❌ 오류: 음성 파일을 찾을 수 없습니다: {VOICE_PATH}")
        return

    try:
        client = ElevenLabs(api_key=API_KEY)
        
        # 1. 기존 보이스 확인
        print("🔍 기존 보이스 목록 확인 중...")
        response = client.voices.get_all()
        for voice in response.voices:
            if voice.name == VOICE_NAME:
                print(f"✅ 이미 등록된 보이스를 찾았습니다!")
                print(f"   Name: {voice.name}")
                print(f"   Voice ID: {voice.voice_id}")
                return voice.voice_id

        # 2. 없으면 새로 등록
        print(f"🎤 '{VOICE_NAME}' 보이스 새로 등록 중... (파일: {os.path.basename(VOICE_PATH)})")
        
        # client.voices.add 대신 client.voices.ivc.create 사용?
        # 아니면 client.clone()을 사용해야 할 수도 있음.
        # 하지만 debug 결과 client.voices.ivc.create가 존재함.
        
        # 파일 핸들 준비 (리스트 형태여야 함, 하지만 라이브러리 버전에 따라 다를 수 있음)
        # 보통 files={"files": ("filename", open(...), "content_type")} 형태나 리스트
        
        # 시도 1: client.clone 사용 (가장 일반적인 방법이지만 client.clone이 없다고 함)
        # 시도 2: client.voices.add (없음)
        # 시도 3: client.voices.ivc.add (없음)
        # 시도 4: client.voices.ivc.create (있음!)
        
        voice = client.voices.ivc.create(
            name=VOICE_NAME,
            description="Created by Itto MVP for Real-time Interpretation",
            files=[open(VOICE_PATH, "rb")]
        )
        
        print(f"✅ 보이스 등록 완료!")
        print(f"   Voice ID: {voice.voice_id}")
        return voice.voice_id

    except Exception as e:
        print(f"❌ 오류 발생: {e}")
        return None

if __name__ == "__main__":
    setup_voice()
