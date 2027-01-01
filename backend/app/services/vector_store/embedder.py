import os
from typing import List
import numpy as np
from sentence_transformers import SentenceTransformer
from app.config import settings

def resolve_local_model_path(model_name: str) -> str:
    """Checks project-local models/phase2_cache/<repo_with__> before passing model_name through."""
    root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
    candidate = os.path.join(root_dir, "models", "phase2_cache", model_name.replace("/", "__"))
    if os.path.isdir(candidate) and os.path.exists(os.path.join(candidate, "config.json")):
        return candidate
    return model_name


def is_e5_model(model_name: str) -> bool:
    return "e5" in (model_name or "").lower()


def format_e5_passages(texts: List[str], model_name: str) -> List[str]:
    if is_e5_model(model_name):
        return [t if t.startswith("passage: ") else f"passage: {t}" for t in texts]
    return texts


def format_e5_query(query: str, model_name: str) -> str:
    if is_e5_model(model_name):
        return query if query.startswith("query: ") else f"query: {query}"
    return query


class MultilingualEmbedder:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(MultilingualEmbedder, cls).__new__(cls)
            cls._instance._initialize()
        return cls._instance

    def _initialize(self):
        # Guarantee offline safety
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"

        self.model_name = settings.EMBEDDING_MODEL
        load_target = resolve_local_model_path(self.model_name)
        print(f"Loading embedding model: {self.model_name} from {load_target} (Device: {settings.DEVICE})...")
        try:
            self.model = SentenceTransformer(
                load_target,
                device=settings.DEVICE,
                local_files_only=True
            )
            self.dimension = self.model.get_sentence_embedding_dimension()
            print(f"Embedding model loaded successfully. Dimension: {self.dimension}")
        except Exception as e:
            print(f"Warning loading local model: {e}. Trying fallback...")
            self.model_name = "all-MiniLM-L6-v2"
            self.model = SentenceTransformer("all-MiniLM-L6-v2", device="cpu", local_files_only=True)
            self.dimension = self.model.get_sentence_embedding_dimension()

    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        formatted = format_e5_passages(texts, self.model_name)
        embeddings = self.model.encode(formatted, show_progress_bar=False, normalize_embeddings=True)
        return embeddings.tolist()

    def embed_query(self, query: str) -> List[float]:
        formatted = format_e5_query(query, self.model_name)
        embedding = self.model.encode(formatted, show_progress_bar=False, normalize_embeddings=True)
        return embedding.tolist()
