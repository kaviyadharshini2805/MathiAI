"""
Re-ingests all DocumentChunk records from SQLite (read-only) into the separate
multilingual-e5-small ChromaDB collection using explicit `passage: ` prefixes.
Leaves the existing MiniLM `./chroma_data` directory completely untouched.
"""
import os
import sys

import numpy as np
if not hasattr(np, "float_"):
    np.float_ = np.float64
if not hasattr(np, "int_"):
    np.int_ = np.int64
if not hasattr(np, "uint"):
    np.uint = np.uint64

os.environ["ANONYMIZED_TELEMETRY"] = "False"
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BACKEND_DIR = os.path.join(ROOT_DIR, "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

import chromadb
from chromadb.config import Settings as ChromaSettings
from sentence_transformers import SentenceTransformer

from app.config import settings
from app.db.session import SessionLocal
from app.models.document import DocumentChunk
from app.services.vector_store.embedder import format_e5_passages, resolve_local_model_path

E5_MODEL_NAME = "intfloat/multilingual-e5-small"


def reingest_e5_small() -> int:
    target_dir = os.path.abspath(os.path.join(ROOT_DIR, settings.CHROMA_E5_PERSIST_DIRECTORY))
    col_name = settings.CHROMA_E5_COLLECTION_NAME
    os.makedirs(target_dir, exist_ok=True)

    load_path = resolve_local_model_path(E5_MODEL_NAME)
    print(f"Loading {E5_MODEL_NAME} from {load_path} (local_files_only=True)...")
    model = SentenceTransformer(load_path, device=settings.DEVICE, local_files_only=True)

    db = SessionLocal()
    try:
        chunks = db.query(DocumentChunk).all()
        if not chunks:
            print("No chunks found in SQLite database.")
            return 0

        ids, docs, metas, raw_texts = [], [], [], []
        for ch in chunks:
            doc = ch.document
            ids.append(ch.id)
            docs.append(ch.content)
            raw_texts.append(ch.content)
            metas.append({
                "document_id": doc.id,
                "doc_number": doc.document_number,
                "scheme_code": doc.scheme.code,
                "scheme_title": doc.scheme.title_en,
                "page_number": ch.page_number,
                "effective_date": str(doc.effective_date),
                "status": doc.status,
                "source_url": doc.source_url,
            })
    finally:
        db.close()

    formatted = format_e5_passages(raw_texts, E5_MODEL_NAME)
    print(f"Embedding {len(formatted)} chunks with 'passage: ' prefix...")
    embeddings = model.encode(formatted, show_progress_bar=False, normalize_embeddings=True).tolist()

    client = chromadb.PersistentClient(path=target_dir, settings=ChromaSettings(anonymized_telemetry=False))
    collection = client.get_or_create_collection(name=col_name, metadata={"hnsw:space": "cosine"})
    collection.upsert(ids=ids, embeddings=embeddings, documents=docs, metadatas=metas)

    count = collection.count()
    print(f"Done. Collection '{col_name}' at '{target_dir}' now holds {count} chunks (SQLite had {len(ids)}).")
    print("Existing MiniLM './chroma_data' was NOT touched.")
    return count


if __name__ == "__main__":
    reingest_e5_small()
