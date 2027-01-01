from typing import List
from app.config import settings
from app.services.llm.base import BaseLLMProvider
from app.services.llm.prompts import build_citizen_prompt
from app.services.vector_store.chroma_service import VectorSearchResult


class GeminiProvider(BaseLLMProvider):
    def __init__(self, api_key: str):
        self.api_key = api_key
        try:
            import google.generativeai as genai
            genai.configure(api_key=self.api_key)
            self.model = genai.GenerativeModel(settings.LLM_MODEL_NAME or "gemini-1.5-flash")
            self.is_active = True
        except Exception as e:
            print(f"Warning initializing Gemini: {e}")
            self.is_active = False

    def generate_response(
        self,
        query: str,
        retrieved_passages: List[VectorSearchResult],
        response_lang: str = "en",
    ) -> str:
        if not self.is_active:
            raise RuntimeError("Gemini model is not configured properly.")
        prompt = build_citizen_prompt(query, retrieved_passages, response_lang=response_lang)
        response = self.model.generate_content(prompt, request_options={"timeout": 20})
        return response.text.strip()
