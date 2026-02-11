import os
import io
import time
from elevenlabs.client import ElevenLabs
from elevenlabs import VoiceSettings
from dotenv import load_dotenv

load_dotenv()

class TTSService:
    def __init__(self):
        api_key = os.getenv("ELEVENLABS_API_KEY")
        if not api_key:
            print("❌ ElevenLabs API Key missing")
            self.client = None
        else:
            self.client = ElevenLabs(api_key=api_key)
            
        # Default Settings
        self.model_id = "eleven_flash_v2_5"
        self.default_voice_id = "21m00Tcm4TlvDq8ikWAM" # Rachel
        
    def generate_audio(self, text: str, voice_id: str = None) -> bytes:
        """
        Generates audio for the given text.
        Returns: MP3 audio bytes
        """
        if not self.client:
            return None
            
        try:
            target_voice = voice_id if voice_id else self.default_voice_id
            
            audio_generator = self.client.text_to_speech.convert(
                text=text,
                voice_id=target_voice,
                model_id=self.model_id,
                voice_settings=VoiceSettings(
                    stability=0.5,
                    similarity_boost=0.8
                )
            )
            
            audio_bytes = b"".join(audio_generator)
            return audio_bytes
            
        except Exception as e:
            print(f"❌ TTS Generation Error: {e}")
            return None
