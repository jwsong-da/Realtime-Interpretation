import os
import json
from deepgram import DeepgramClient
from deepgram.core.events import EventType
from deepgram.extensions.types.sockets import ListenV1MediaMessage, ListenV1SocketClientResponse
from dotenv import load_dotenv

load_dotenv()

class DeepgramService:
    def __init__(self, callback_transcript, callback_utterance_end):
        # SDK v5: DeepgramClient() automatically uses DEEPGRAM_API_KEY env var
        self.client = DeepgramClient()
        self.connection = None
        self.callback_transcript = callback_transcript
        self.callback_utterance_end = callback_utterance_end

    @property
    def is_connected(self):
        return self.connection is not None

    def start(self):
        try:
            # SDK v5: For real-time language detection, use language="multi" with Nova models
            # Audio format: WebM container with Opus codec (from MediaRecorder)
            # Must specify encoding=opus for Deepgram to recognize WebM/Opus streams
            self._ctx_manager = self.client.listen.v1.connect(
                model="nova-3",
                language="multi",  # Multi-language auto-detection
                encoding="opus",   # Opus codec (inside WebM container)
                smart_format=True,
                interim_results=True
            )
            self.connection = self._ctx_manager.__enter__()
            
            # SDK v5: Use EventType handlers instead of LiveTranscriptionEvents
            def on_open(event):
                print("✅ Deepgram Connected")
            
            def on_message(message: ListenV1SocketClientResponse):
                self._on_message(message)
            
            def on_close(event):
                print("🔌 Deepgram Connection Closed Event")
                self.connection = None
            
            def on_error(error):
                print(f"❌ Deepgram Error Event: {error}")
                self.connection = None
            
            self.connection.on(EventType.OPEN, on_open)
            self.connection.on(EventType.MESSAGE, on_message)
            self.connection.on(EventType.CLOSE, on_close)
            self.connection.on(EventType.ERROR, on_error)
            
            # Start listening
            self.connection.start_listening()
            
            return True
            
        except Exception as e:
            print(f"❌ Deepgram Start Error: {e}")
            import traceback
            traceback.print_exc()
            return False

    def send_audio(self, audio_data: bytes):
        if self.connection:
            # SDK v5: Use send_media() with ListenV1MediaMessage
            try:
                # print(f"DEBUG: Sending {len(audio_data)} bytes to Deepgram")
                message = ListenV1MediaMessage(audio_data)
                self.connection.send_media(message)
            except Exception as e:
                print(f"❌ Error sending audio to Deepgram: {e}")
                # Reset connection on send error to prevent infinite loop
                self.stop()
        else:
            # Silent drop or rate-limited log to avoid spam
            pass

    def stop(self):
        if self.connection:
            try:
                # SDK v5: Proper exit for the context manager
                if hasattr(self, '_ctx_manager'):
                    self._ctx_manager.__exit__(None, None, None)
            except Exception as e:
                print(f"Deepgram stop error: {e}")
            finally:
                self.connection = None
                print("🔌 Deepgram Connection Closed & Reset")

    def _on_message(self, message: ListenV1SocketClientResponse):
        """Handle incoming Deepgram message (SDK v5 format)"""
        try:
            # Check message type
            msg_type = getattr(message, "type", "unknown")
            
            # Handle transcript messages
            if msg_type == "Results":
                # Extract transcript text
                if hasattr(message, "channel") and message.channel:
                    alternatives = message.channel.alternatives
                    if alternatives and len(alternatives) > 0:
                        transcript = alternatives[0].transcript
                        is_final = message.is_final
                       
                        # Extract detected language (when using language="multi")
                        detected_lang = None
                        if hasattr(message.channel, "detected_language"):
                            detected_lang = message.channel.detected_language
                        
                        if transcript:
                            # Pass detected_language to callback for routing
                            self.callback_transcript(transcript, is_final, detected_lang)
            
            # Handle utterance end messages
            elif msg_type == "UtteranceEnd":
                if self.callback_utterance_end:
                    self.callback_utterance_end()
                    
        except Exception as e:
            print(f"Error processing Deepgram message: {e}")
            import traceback
            traceback.print_exc()
