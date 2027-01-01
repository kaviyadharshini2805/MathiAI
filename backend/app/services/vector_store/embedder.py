import glob
import logging
import os
import time
from typing import List, Optional
from sentence_transformers import SentenceTransformer
from app.config import settings

logger = logging.getLogger(__name__)


def resolve_local_model_path(model_name: str) -> str:
    """Checks project-local models/phase2_cache/<repo_with__> before passing model_name through."""
    root_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..", ".."))
    candidate = os.path.join(root_dir, "models", "phase2_cache", model_name.replace("/", "__"))
    if os.path.isdir(candidate) and os.path.exists(os.path.join(candidate, "config.json")):
        return candidate
    return model_name


def get_hf_cache_dir() -> str:
    """Resolves configurable HF cache directory from settings/env."""
    if settings.HF_HOME:
        os.environ["HF_HOME"] = settings.HF_HOME
        return os.path.join(settings.HF_HOME, "hub")
    env_home = os.environ.get("HF_HOME")
    if env_home:
        return os.path.join(env_home, "hub")
    return os.path.expanduser(os.path.join("~", ".cache", "huggingface", "hub"))


def cleanup_incomplete_hf_blobs(model_name: str, cache_dir: Optional[str] = None) -> int:
    """
    Removes corrupted/interrupted `.incomplete` blobs for the target model in the
    Hugging Face hub cache so subsequent downloads do not hit HTTP 416 errors.
    """
    hub_dir = cache_dir or get_hf_cache_dir()
    repo_folder = "models--" + model_name.replace("/", "--")
    blobs_dir = os.path.join(hub_dir, repo_folder, "blobs")
    if not os.path.isdir(blobs_dir):
        return 0
    removed = 0
    for path in glob.glob(os.path.join(blobs_dir, "*.incomplete")):
        try:
            os.remove(path)
            removed += 1
            logger.warning("Removed incomplete Hugging Face cache blob: %s", os.path.basename(path))
        except OSError as exc:
            logger.warning("Failed to remove incomplete blob %s: %s", os.path.basename(path), exc)
    return removed


def _is_range_or_corrupt_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    return any(tok in msg for tok in ("416", "range not satisfiable", "incomplete", "corrupt", "safetensors", "truncated"))


def load_sentence_transformer_safe(
    model_name: str,
    device: str = "cpu",
    local_files_only: bool = True,
    max_retries: int = 3,
    cache_dir: Optional[str] = None,
) -> SentenceTransformer:
    """
    Loads a SentenceTransformer with `.incomplete` blob recovery and exponential
    backoff for transient download / HTTP 416 errors.
    """
    cleanup_incomplete_hf_blobs(model_name, cache_dir=cache_dir)
    last_exc: Optional[Exception] = None
    attempts = 1 if local_files_only else max(1, max_retries)
    for attempt in range(1, attempts + 1):
        try:
            return SentenceTransformer(model_name, device=device, local_files_only=local_files_only)
        except Exception as exc:
            last_exc = exc
            if _is_range_or_corrupt_error(exc):
                cleanup_incomplete_hf_blobs(model_name, cache_dir=cache_dir)
            if attempt < attempts:
                wait_s = min(8.0, 1.5 * (2 ** (attempt - 1)))
                logger.warning(
                    "Model load failed for %s (attempt %d/%d): %s. Retrying in %.1fs...",
                    model_name, attempt, attempts, exc, wait_s,
                )
                time.sleep(wait_s)
    raise RuntimeError(f"Failed to load embedding model '{model_name}': {last_exc}") from last_exc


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
        if settings.HF_HOME:
            os.environ["HF_HOME"] = settings.HF_HOME
        if settings.HF_HUB_OFFLINE:
            os.environ["HF_HUB_OFFLINE"] = "1"
            os.environ["TRANSFORMERS_OFFLINE"] = "1"

        self.model_name = settings.EMBEDDING_MODEL
        self.ready = False
        load_target = resolve_local_model_path(self.model_name)
        logger.info("Loading embedding model: %s (device=%s, offline=%s)", self.model_name, settings.DEVICE, settings.HF_HUB_OFFLINE)
        try:
            self.model = load_sentence_transformer_safe(
                load_target,
                device=settings.DEVICE,
                local_files_only=settings.HF_HUB_OFFLINE,
                max_retries=settings.HF_MAX_RETRIES,
            )
            self.dimension = self.model.get_embedding_dimension() if hasattr(self.model, "get_embedding_dimension") else self.model.get_sentence_embedding_dimension()
            self.ready = True
            logger.info("Embedding model loaded successfully (dim=%d)", self.dimension)
        except Exception as e:
            logger.warning("Primary embedding model load failed (%s); falling back to local all-MiniLM-L6-v2", e)
            self.model_name = "all-MiniLM-L6-v2"
            self.model = load_sentence_transformer_safe(
                resolve_local_model_path("sentence-transformers/all-MiniLM-L6-v2"),
                device="cpu",
                local_files_only=True,
                max_retries=1,
            )
            self.dimension = self.model.get_embedding_dimension() if hasattr(self.model, "get_embedding_dimension") else self.model.get_sentence_embedding_dimension()
            self.ready = True

    def embed_texts(self, texts: List[str]) -> List[List[float]]:
        if not texts:
            return []
        formatted = format_e5_passages(texts, self.model_name)
        embeddings = self.model.encode(formatted, show_progress_bar=False, normalize_embeddings=True)
        return embeddings.tolist()

    def embed_query(self, query: str) -> List[float]:
        if not query or not query.strip():
            raise ValueError("Cannot embed an empty query.")
        formatted = format_e5_query(query.strip(), self.model_name)
        embedding = self.model.encode(formatted, show_progress_bar=False, normalize_embeddings=True)
        return embedding.tolist()
