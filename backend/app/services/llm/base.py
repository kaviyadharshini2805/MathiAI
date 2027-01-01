from abc import ABC, abstractmethod
from typing import List, Dict, Any
from app.services.vector_store.chroma_service import VectorSearchResult

class BaseLLMProvider(ABC):
    @abstractmethod
    def generate_response(
        self,
        query: str,
        retrieved_passages: List[VectorSearchResult],
        response_lang: str = "en"
    ) -> str:
        """Generates evidence-grounded response strictly citing provided passages."""
        pass
