import json
import logging
import os
from typing import List, Dict, Any, Optional

logger = logging.getLogger(__name__)

# NumPy 2.0 compatibility patch for ChromaDB 0.4.x
import numpy as np
if not hasattr(np, "float_"):
    np.float_ = np.float64
if not hasattr(np, "int_"):
    np.int_ = np.int64
if not hasattr(np, "uint"):
    np.uint = np.uint64

# Disable telemetry noise
os.environ["ANONYMIZED_TELEMETRY"] = "False"
import chromadb
try:
    import chromadb.telemetry.posthog
    class DummyPosthog:
        def capture(self, *args, **kwargs): pass
    chromadb.telemetry.posthog.Posthog = lambda *args, **kwargs: DummyPosthog()
except Exception:
    pass

from chromadb.config import Settings as ChromaSettings
from app.config import settings
from app.services.vector_store.embedder import MultilingualEmbedder

class VectorSearchResult:
    def __init__(self, chunk_id: str, document_id: str, doc_number: str, scheme_code: str,
                 scheme_title: str, page_number: int, content: str, score: float,
                 effective_date: str, status: str, source_url: str,
                 amendment_note: Optional[str] = None):
        self.chunk_id = chunk_id
        self.document_id = document_id
        self.doc_number = doc_number
        self.scheme_code = scheme_code
        self.scheme_title = scheme_title
        self.page_number = page_number
        self.content = content
        self.score = score
        self.effective_date = effective_date
        self.status = status
        self.source_url = source_url
        self.amendment_note = amendment_note

    def to_dict(self) -> Dict[str, Any]:
        return {
            "chunk_id": self.chunk_id,
            "document_id": self.document_id,
            "doc_number": self.doc_number,
            "scheme_code": self.scheme_code,
            "scheme_title": self.scheme_title,
            "page_number": self.page_number,
            "content": self.content,
            "score": round(self.score, 4),
            "effective_date": self.effective_date,
            "status": self.status,
            "source_url": self.source_url,
        }

class ChromaVectorService:
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super(ChromaVectorService, cls).__new__(cls)
            cls._instance._initialize()
        return cls._instance

    def _initialize(self):
        self.embedder = MultilingualEmbedder()
        if "e5" in (self.embedder.model_name or "").lower():
            persist_dir = settings.CHROMA_E5_PERSIST_DIRECTORY
            col_name = settings.CHROMA_E5_COLLECTION_NAME
        else:
            persist_dir = settings.CHROMA_PERSIST_DIRECTORY
            col_name = settings.CHROMA_COLLECTION_NAME

        os.makedirs(persist_dir, exist_ok=True)
        self.persist_directory = persist_dir
        self.collection_name = col_name
        self.client = chromadb.PersistentClient(
            path=persist_dir,
            settings=ChromaSettings(anonymized_telemetry=False)
        )
        self.collection = self.client.get_or_create_collection(
            name=col_name,
            metadata={"hnsw:space": "cosine"}
        )

        self.persist_dir = persist_dir
        self.col_name = col_name
        self._verify_or_init_index_metadata()

    def _meta_path(self) -> str:
        return os.path.join(self.persist_dir, f"{self.col_name}.index_meta.json")

    def _verify_or_init_index_metadata(self) -> None:
        """
        Persists (model_name, dimension, normalize) alongside the vector index and
        fails fast on mismatch between ingestion and retrieval models.
        """
        expected = {
            "model_name": str(self.embedder.model_name),
            "dimension": int(self.embedder.dimension),
            "normalize": True,
        }
        path = self._meta_path()
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                existing = json.load(f)
            if (
                existing.get("dimension") != expected["dimension"]
                or existing.get("normalize") != expected["normalize"]
                or existing.get("model_name") != expected["model_name"]
            ):
                raise RuntimeError(
                    f"Vector index embedding mismatch for '{self.col_name}': "
                    f"index expects {existing}, active embedder is {expected}."
                )
        elif os.path.isdir(self.persist_dir):
            try:
                if self.collection.count() > 0:
                    with open(path, "w", encoding="utf-8") as f:
                        json.dump(expected, f, indent=2)
            except Exception as exc:
                logger.warning("Could not write index metadata file: %s", exc)

    def add_chunks(self, chunks_data: List[Dict[str, Any]]):
        if not chunks_data:
            return
        os.makedirs(self.persist_dir, exist_ok=True)
        path = self._meta_path()
        if not os.path.exists(path):
            with open(path, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "model_name": str(self.embedder.model_name),
                        "dimension": int(self.embedder.dimension),
                        "normalize": True,
                    },
                    f,
                    indent=2,
                )

        ids = [c["id"] for c in chunks_data]
        documents = [c["text"] for c in chunks_data]
        metadatas = [c["metadata"] for c in chunks_data]
        embeddings = self.embedder.embed_texts(documents)

        self.collection.upsert(
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas
        )

    def health_check(self) -> Dict[str, Any]:
        try:
            count = self.collection.count()
            return {"ready": count > 0, "chunk_count": int(count), "collection": self.collection.name}
        except Exception as exc:
            logger.warning("ChromaDB health check failed: %s", exc)
            return {"ready": False, "chunk_count": 0, "error": "vector_store_unavailable"}

    def search(
        self,
        query: str,
        top_k: int = 5,
        filter_metadata: Optional[Dict[str, Any]] = None,
        prefer_active: bool = True,
        apply_clause_supersession: bool = True,
    ) -> List[VectorSearchResult]:
        if not query or not query.strip():
            return []
        try:
            if self.collection.count() == 0:
                logger.warning("Vector collection '%s' is empty; returning no results.", self.collection.name)
                return []
        except Exception as exc:
            logger.error("Failed checking vector collection state: %s", exc)
            return []

        query_embedding = self.embedder.embed_query(query)
        fetch_k = max(top_k, 20) if (prefer_active and apply_clause_supersession) else top_k
        
        filter_list = []
        if prefer_active:
            filter_list.append({"status": {"$ne": "superseded"}})
        if filter_metadata:
            for k, v in filter_metadata.items():
                if v is not None:
                    filter_list.append({k: v})

        if len(filter_list) > 1:
            chroma_where = {"$and": filter_list}
        elif len(filter_list) == 1:
            chroma_where = filter_list[0]
        else:
            chroma_where = None

        try:
            results = self.collection.query(
                query_embeddings=[query_embedding],
                n_results=fetch_k,
                where=chroma_where
            )
        except Exception as e:
            # Never silently drop prefer_active / superseded filter on failure
            logger.error("ChromaDB query failed (prefer_active=%s): %s", prefer_active, e)
            return []

        search_results: List[VectorSearchResult] = []
        if not results or not results["ids"] or not results["ids"][0]:
            if prefer_active:
                return self.search(
                    query,
                    top_k=top_k,
                    filter_metadata=filter_metadata,
                    prefer_active=False,
                    apply_clause_supersession=False,
                )
            return []

        ids = results["ids"][0]
        docs = results["documents"][0]
        metas = results["metadatas"][0]
        distances = results["distances"][0] if "distances" in results and results["distances"] else [0.0] * len(ids)

        for i in range(len(ids)):
            meta = metas[i] if metas else {}
            distance = distances[i]
            similarity = max(0.0, 1.0 - distance)

            search_results.append(VectorSearchResult(
                chunk_id=ids[i],
                document_id=str(meta.get("document_id", "")),
                doc_number=str(meta.get("doc_number", "")),
                scheme_code=str(meta.get("scheme_code", "")),
                scheme_title=str(meta.get("scheme_title", "")),
                page_number=int(meta.get("page_number", 1)),
                content=docs[i],
                score=similarity,
                effective_date=str(meta.get("effective_date", "")),
                status=str(meta.get("status", "active")),
                source_url=str(meta.get("source_url", ""))
            ))

        if prefer_active and apply_clause_supersession:
            from app.services.reasoning.clause_supersession import apply_clause_downranking, load_supersession_rules
            rules = load_supersession_rules()
            if rules:
                return apply_clause_downranking(search_results, rules, top_k=top_k)

        return search_results[:top_k]
