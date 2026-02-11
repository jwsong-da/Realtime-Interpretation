import time
import asyncio
from .deepgram_service import DeepgramService
from .llm_service import LLMService
from .tts_service import TTSService

class InterpretationService:
    def __init__(self, lang_a="ko", lang_b="en"):
        self.lang_a = lang_a
        self.lang_b = lang_b
        
        self.llm = LLMService()
        self.tts = TTSService()
        self.stt = DeepgramService(
            callback_transcript=self.on_stt_transcript,
            callback_utterance_end=self.on_stt_utterance_end
        )
        
        # Buffer State (Merge Logic)
        self.pending_transcript = ""
        self.last_merge_time = 0
        self.STT_MERGE_TIMEOUT = 0.8
        
        # Audio Output Queue (for WebSocket)
        self.result_queue = asyncio.Queue()

    def start(self):
        # Don't start Deepgram immediately - wait for first audio
        print("    [Init] InterpretationService ready (Deepgram will connect on first audio)")
        pass
        
    def stop(self):
        # Always try to stop if service overrides logic
        self.stt.stop()

    def process_audio(self, audio_data: bytes):
        # TEMPORARILY DISABLED auto-reconnect to debug format issues
        # Only connect once, don't reconnect on error
        if not self.stt.is_connected:
            # Only connect on the very first audio chunk
            if not hasattr(self, '_attempted_connection'):
                print(f"    [Deepgram] Connecting... (First Audio) {len(audio_data)} bytes")
                self.stt.start()
                self._attempted_connection = True
            else:
                # Don't reconnect after error - just drop audio
                return
        
        self.stt.send_audio(audio_data)

    def on_stt_transcript(self, transcript: str, is_final: bool, detected_lang: str = None):
        """
        Callback for STT transcripts from Deepgram (SDK v5 format)
        Args:
            transcript: Transcribed text
            is_final: Whether this is a final transcript
            detected_lang: BCP-47 language code detected by Deepgram (e.g., "ko", "en")
        """
        if not transcript: 
            return
        
        # Debug log for detected language
        if detected_lang and is_final:
            print(f"    [STT] Detected Language: {detected_lang}")
        
        if is_final:
            is_complete = transcript.strip().endswith(('.', '?', '!'))
            current_time = time.time()
            
            if is_complete:
                full_text = (self.pending_transcript + " " + transcript).strip()
                self.pending_transcript = ""
                self.handle_complete_sentence(full_text, detected_lang)
            else:
                self.pending_transcript = (self.pending_transcript + " " + transcript).strip()
                self.last_merge_time = current_time
                # Store detected language for the pending buffer
                self.last_detected_lang = detected_lang

    def on_stt_utterance_end(self):
        """Handle utterance end event - flush any pending transcript"""
        if self.pending_transcript:
            # Use stored language or default
            lang = getattr(self, 'last_detected_lang', None)
            self.handle_complete_sentence(self.pending_transcript, lang)
            self.pending_transcript = ""

    def handle_complete_sentence(self, text: str, detected_lang: str = None):
        print(f"🎤 Input: {text} (Detected: {detected_lang})")
        
        # 1. Determine Input Language
        # fallback to simple char check if detect is missing
        if not detected_lang:
             detected_lang = "ko" if any(ord('가') <= ord(c) <= ord('힣') for c in text) else "en"
        
        # Normalize Deepgram lang codes (e.g., 'ko' -> 'ko', 'en-US' -> 'en')
        input_lang_code = detected_lang.split('-')[0]
        
        # 2. Determine Target Language
        if input_lang_code == self.lang_a:
            target_lang_code = self.lang_b
        elif input_lang_code == self.lang_b:
            target_lang_code = self.lang_a
        else:
            # If detected language is neither A nor B, default to B (assuming A is user's primary?)
            # Or ignore? For now, let's just default to B if it looks like A, else A.
            # Robust fallback: If Korean chars -> Target is B (e.g. En/Ja). Else -> Target is A (Ko).
            target_lang_code = self.lang_b if input_lang_code == 'ko' else self.lang_a

        # Map code to Full Name for LLM
        lang_map = {
            "en": "English",
            "ko": "Korean",
            "ja": "Japanese",
            "zh": "Chinese",
            "es": "Spanish",
            "fr": "French"
        }
        target_lang_name = lang_map.get(target_lang_code, "English")
        
        print(f"🔄 Routing: {input_lang_code} -> {target_lang_code} ({target_lang_name})")
        
        # 3. Translate
        translated_text, _ = self.llm.translate_and_refine(text, target_lang_name)
        print(f"🌐 Translated: {translated_text}")
        
        # 4. TTS (Use correct voice for target language? For now, single voice.)
        # TODO: Support multi-voice based on speaker language?
        # ElevenLabs 'Rachel' is English/Multilingual v2. It works for most.
        audio_bytes = self.tts.generate_audio(translated_text)
        
        # 5. Enqueue Result
        if audio_bytes:
            self.result_queue.put_nowait({
                "type": "audio",
                "data": audio_bytes,
                "text": translated_text,
                "original": text,
                "detected_lang": input_lang_code
            })
