import os
import asyncio
import uvicorn
from fastapi import FastAPI, WebSocket, Request
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from fastapi.responses import HTMLResponse, JSONResponse
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

app = FastAPI(title="Real-time Interpretation Server")

# Static files and templates
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
STATIC_DIR = os.path.join(BASE_DIR, "static")
TEMPLATES_DIR = os.path.join(BASE_DIR, "templates")

os.makedirs(STATIC_DIR, exist_ok=True)
os.makedirs(TEMPLATES_DIR, exist_ok=True)

app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
templates = Jinja2Templates(directory=TEMPLATES_DIR)


@app.get("/", response_class=HTMLResponse)
async def get_home(request: Request):
    return templates.TemplateResponse("index.html", {"request": request})


@app.get("/api/deepgram-key")
async def get_deepgram_key():
    """Provide Deepgram API key to frontend (in production, use temporary tokens)"""
    key = os.getenv("DEEPGRAM_API_KEY")
    if not key:
        return JSONResponse({"error": "DEEPGRAM_API_KEY not set"}, status_code=500)
    return {"key": key}


@app.websocket("/ws/translate")
async def translate_endpoint(websocket: WebSocket, lang_a: str = "ko", lang_b: str = "en"):
    """
    WebSocket for translation + TTS only.
    Receives: JSON with transcript text and detected language
    Sends: JSON with translation text + binary audio data
    """
    await websocket.accept()
    print(f"    [WS] Client connected (lang_a={lang_a}, lang_b={lang_b})")

    # Import services (lazy to avoid import errors on startup)
    from app.services.llm_service import LLMService
    from app.services.tts_service import TTSService

    llm = LLMService()
    tts = TTSService()

    # Language mapping
    lang_map = {
        "en": "English", "ko": "Korean", "ja": "Japanese",
        "zh": "Chinese", "es": "Spanish", "fr": "French"
    }

    async def process_translation(data: dict):
        """Process a single translation request asynchronously"""
        import time
        from datetime import datetime
        
        # Dual-channel protocol
        channel = data.get("channel", "")  # 'left' or 'right'
        transcript = data.get("transcript", "").strip()
        source_lang = data.get("source_lang", "")
        target_lang = data.get("target_lang", "")

        if not transcript or not channel:
            return

        target_lang_name = lang_map.get(target_lang, "English")
        
        # Timestamp: STT Complete
        ts_stt = time.time()
        ts_str = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        print(f"\n⏱️  [{ts_str}] STT Complete [{channel.upper()}]")
        print(f"    🎤 Input: {transcript} ({source_lang})")

        # Timestamp: LLM Start
        ts_llm_start = time.time()
        ts_str = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        print(f"    [{ts_str}] LLM Translation Start ({source_lang} → {target_lang_name})")
        
        # Translate (run in thread to avoid blocking)
        import asyncio
        loop = asyncio.get_event_loop()
        translated_text, llm_internal_time = await loop.run_in_executor(
            None, llm.translate_and_refine, transcript, target_lang_name
        )
        
        # Timestamp: LLM End
        ts_llm_end = time.time()
        ts_str = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        llm_external_latency = (ts_llm_end - ts_llm_start) * 1000
        llm_internal_latency = llm_internal_time * 1000
        print(f"    [{ts_str}] LLM Translation Complete")
        print(f"    ⏱️  External: {llm_external_latency:.0f}ms | Internal (API): {llm_internal_latency:.0f}ms | Overhead: {(llm_external_latency - llm_internal_latency):.0f}ms")
        print(f"    🌐 Translation: {translated_text}")

        # Determine target channel (opposite of source)
        target_channel = "right" if channel == "left" else "left"

        # Send translation to opposite channel
        await websocket.send_json({
            "type": "translation",
            "target_channel": target_channel,
            "original": transcript,
            "translation": translated_text,
            "source_lang": source_lang,
            "target_lang": target_lang
        })

        # Timestamp: TTS Start
        ts_tts_start = time.time()
        ts_str = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        print(f"    [{ts_str}] TTS Generation Start")
        
        # Generate TTS audio (run in thread to avoid blocking)
        audio_bytes = await loop.run_in_executor(
            None, tts.generate_audio, translated_text
        )
        
        # Timestamp: TTS End
        ts_tts_end = time.time()
        ts_str = datetime.now().strftime("%H:%M:%S.%f")[:-3]
        tts_latency = (ts_tts_end - ts_tts_start) * 1000
        
        if audio_bytes:
            await websocket.send_bytes(audio_bytes)
            print(f"    [{ts_str}] TTS Generation Complete ({tts_latency:.0f}ms)")
            
        # Total latency (using internal LLM time for accuracy)
        total_latency = (ts_tts_end - ts_stt) * 1000
        print(f"    ✅ Total Pipeline: {total_latency:.0f}ms (LLM: {llm_internal_latency:.0f}ms, TTS: {tts_latency:.0f}ms)\n")

    try:
        while True:
            message = await websocket.receive()

            if message.get("type") == "websocket.disconnect":
                print("    [WS] Client disconnected")
                break

            if "text" in message:
                import json
                try:
                    data = json.loads(message["text"])
                except json.JSONDecodeError:
                    continue

                # Process translation in parallel (non-blocking)
                import asyncio
                asyncio.create_task(process_translation(data))

    except Exception as e:
        print(f"    [WS] Error: {e}")
    finally:
        try:
            await websocket.close()
        except Exception:
            pass
        print("    [WS] Connection closed")


if __name__ == "__main__":
    uvicorn.run("server:app", host="0.0.0.0", port=8000, reload=True)
