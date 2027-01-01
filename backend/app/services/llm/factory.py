import os
from app.config import settings
from app.services.llm.base import BaseLLMProvider
from app.services.llm.local_provider import LocalGroundedProvider
from app.services.llm.gemini_provider import GeminiProvider

class LLMProviderFactory:
    _instance: BaseLLMProvider = None

    @classmethod
    def get_provider(cls) -> BaseLLMProvider:
        if cls._instance is not None:
            return cls._instance

        provider_name = settings.LLM_PROVIDER.lower()
        gemini_key = settings.GEMINI_API_KEY or os.getenv("GEMINI_API_KEY")

        if provider_name == "gemini" and gemini_key:
            print("Initializing Gemini LLM Provider...")
            try:
                cls._instance = GeminiProvider(gemini_key)
                return cls._instance
            except Exception as e:
                print(f"Failed to initialize Gemini ({e}). Falling back to Local Grounded Provider.")

        print("Using Local Grounded Provider (Deterministic Evidence Synthesis)...")
        cls._instance = LocalGroundedProvider()
        return cls._instance
