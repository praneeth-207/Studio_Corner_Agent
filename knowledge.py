"""ChromaDB vector knowledge base for studio FAQs."""

import os
import chromadb

import config

CHROMA_DIR = os.path.join(config.BASE_DIR, "chroma_db")
COLLECTION_NAME = "studio_faq"

_collection = None


def _get_collection():
    """Lazily initialize ChromaDB and upsert the FAQ chunks from config.py."""
    global _collection
    if _collection is not None:
        return _collection

    client = chromadb.PersistentClient(path=CHROMA_DIR)
    _collection = client.get_or_create_collection(name=COLLECTION_NAME)

    # Keep the vector store in sync with FAQ_CHUNKS in config.py
    ids = list(config.FAQ_CHUNKS.keys())
    documents = list(config.FAQ_CHUNKS.values())
    metadatas = [{"topic": topic} for topic in ids]

    _collection.upsert(ids=ids, documents=documents, metadatas=metadatas)
    return _collection


def search_faq(question: str, n_results: int = 2) -> str:
    """Search the studio FAQ knowledge base and return the best matching chunks."""
    if not question or not question.strip():
        return "Please provide a question to search the studio FAQ."

    collection = _get_collection()
    results = collection.query(
        query_texts=[question.strip()],
        n_results=min(n_results, len(config.FAQ_CHUNKS)),
    )

    docs = results.get("documents", [[]])[0]
    if not docs:
        return "No matching FAQ information found."

    return "\n".join(docs)
