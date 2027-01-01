import logging
from typing import List
from app.config import settings
from app.services.llm.base import BaseLLMProvider
from app.services.llm.prompts import build_citizen_prompt
from app.services.vector_store.chroma_service import VectorSearchResult

logger = logging.getLogger(__name__)
SUPPORTED_GEMINI_MODELS = ("gemini-2.0-flash", "gemini-2.5-flash", "gemini-2.5-pro", "gemini-1.5-flash")


class GeminiProvider(BaseLLMProvider):
    def __init__(self, api_key: str):
        self.api_key = api_key
        model_name = settings.LLM_MODEL_NAME or "gemini-2.0-flash"
        if model_name == "gemini-1.5-flash":
            logger.warning("Configured Gemini model 'gemini-1.5-flash' may be deprecated; consider setting LLM_MODEL_NAME=gemini-2.0-flash or gemini-2.5-flash.")
        elif model_name not in SUPPORTED_GEMINI_MODELS:
            logger.warning("Configured Gemini model '%s' is not in known supported list %s.", model_name, SUPPORTED_GEMINI_MODELS)
        try:
            import google.generativeai as genai
            genai.configure(api_key=self.api_key)
            self.model = genai.GenerativeModel(model_name)
            self.model_name = model_name
            self.is_active = True
        except Exception as e:
            logger.warning("Failed initializing Gemini (%s); provider inactive.", type(e).__name__)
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
