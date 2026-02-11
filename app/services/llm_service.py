import os
import time
from openai import OpenAI
import google.generativeai as genai
from dotenv import load_dotenv

load_dotenv()

class LLMService:
    def __init__(self):
        self.openai_client = None
        self.gemini_model = None
        
        # Initialize OpenAI (Primary)
        openai_key = os.getenv("OPENAI_API_KEY")
        if openai_key:
            self.openai_client = OpenAI(api_key=openai_key)
            
        # # Initialize Gemini (Disabled - too slow for real-time)
        # gemini_key = os.getenv("GEMINI_API_KEY")
        # if gemini_key:
        #     genai.configure(api_key=gemini_key)
        #     self.gemini_model = genai.GenerativeModel('gemini-2.5-flash')
            
    def translate_and_refine(self, text: str, target_lang: str) -> tuple[str, float]:
        """
        Translates and refines text to target_language.
        Returns: (translated_text, processing_time)
        """
        start_time = time.time()
        
        system_prompt = f"""
        You are a simultaneous interpreter. The input is a transcript from a Speech-to-Text system, so it may contain recognition errors.
        1. Correct STT errors or typos based on the context, but strictly maintain the original meaning and tone. Do not over-interpret or paraphrase excessively.
        2. Translate the refined text into natural spoken {target_lang}.
        
        Output format:
        Refined: [Refined Input Text]
        Translation: [Translated Text]
        """
        
        raw_content = ""
        
        # # 1. Try Gemini (Disabled - too slow)
        # if self.gemini_model:
        #     try:
        #         gemini_prompt = f"{system_prompt}\n\nInput: {text}"
        #         response = self.gemini_model.generate_content(gemini_prompt)
        #         raw_content = response.text.strip()
        #     except Exception as e:
        #         print(f"⚠️ Gemini Translation Error: {e}")
        
        # Use OpenAI gpt-4o-mini (Primary)
        if self.openai_client:
            try:
                response = self.openai_client.chat.completions.create(
                    model="gpt-4o-mini",
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": text}
                    ],
                    temperature=0.3,
                    max_tokens=200,
                )
                raw_content = response.choices[0].message.content.strip()
            except Exception as e:
                print(f"❌ OpenAI Translation Error: {e}")
                
        processing_time = time.time() - start_time
        
        # Parse Response
        translated_text = raw_content
        for line in raw_content.split('\n'):
            if line.startswith("Translation:"):
                translated_text = line.replace("Translation:", "").strip()
                
        return translated_text, processing_time
