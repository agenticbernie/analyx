import os
from typing import List, Optional

import chromadb
from chromadb.api.types import EmbeddingFunction

from .chunker import Chunk
from .embedding import NGramEmbeddingFunction

_DEFAULT_COLLECTION = "bernorix_papers"
_CHROMA_PERSIST_DIR = os.environ.get(
    "CHROMA_PERSIST_DIR",
    os.path.join(os.path.expanduser("~"), ".bernorix", "chroma_db"),
)
# In Docker the system ``app`` user has ``~ == /nonexistent`` which is not
# writable — fall back to ``/tmp/chroma_db`` so the service doesn't crash
# on Render free-tier or any containerised deployment.
if not os.access(os.path.dirname(_CHROMA_PERSIST_DIR), os.W_OK):
    _CHROMA_PERSIST_DIR = "/tmp/chroma_db"
_DEFAULT_PERSIST_DIR = _CHROMA_PERSIST_DIR


class VectorStore:
    """Lightweight local vector store built on ChromaDB.

    Uses sentence-transformers (all-MiniLM-L6-v2) for embeddings.
    Persists to disk at ``~/.bernorix/chroma_db/`` by default.
    """

    def __init__(
        self,
        collection_name: str = _DEFAULT_COLLECTION,
        persist_directory: str = _DEFAULT_PERSIST_DIR,
        embedding_function: Optional[EmbeddingFunction] = None,
    ) -> None:
        os.makedirs(persist_directory, exist_ok=True)
        self._client = chromadb.PersistentClient(
            path=persist_directory,
            settings=chromadb.config.Settings(
                anonymized_telemetry=False,
                allow_reset=True,
            ),
        )
        self._embedding_fn = embedding_function or NGramEmbeddingFunction()
        self._collection = self._client.get_or_create_collection(
            name=collection_name,
            embedding_function=self._embedding_fn,
            metadata={"hnsw:space": "cosine"},
        )

    @property
    def collection(self):
        return self._collection

    def add_chunks(self, chunks: List[Chunk]) -> int:
        """Add a list of chunks to the vector store.

        Returns the number of chunks added.
        """
        if not chunks:
            return 0

        ids: List[str] = []
        texts: List[str] = []
        metadatas: List[dict] = []

        for chunk in chunks:
            doc_id = (
                f"{chunk.source_file}::p{chunk.page_number}"
                f"::c{chunk.chunk_index}"
            )
            ids.append(doc_id)
            texts.append(chunk.text)
            metadatas.append(
                {
                    "source_file": chunk.source_file,
                    "page_number": str(chunk.page_number),
                    "chunk_index": str(chunk.chunk_index),
                    "section_title": chunk.section_title or "",
                }
            )

        self._collection.add(
            documents=texts,
            ids=ids,
            metadatas=metadatas,
        )
        return len(chunks)

    def get_chunks_by_source(
        self, source_file: str
    ) -> List[dict]:
        """Retrieve all chunks whose ``source_file`` metadata contains *source_file*.

        Uses ChromaDB's ``$contains`` filter on metadata.
        Returns a list of dicts with keys ``text``, ``source_file``,
        ``page_number``, ``chunk_index``, ``section_title``.
        """
        try:
            results = self._collection.get(
                where={"source_file": {"$contains": source_file}},
            )
        except Exception:
            return []

        hits: List[dict] = []
        if not results or not results.get("ids"):
            return hits

        for i in range(len(results["ids"])):
            meta = results["metadatas"][i] if results.get("metadatas") else {}
            hits.append(
                {
                    "text": results["documents"][i] if results.get("documents") else "",
                    "source_file": meta.get("source_file", ""),
                    "page_number": int(meta.get("page_number", 0)),
                    "chunk_index": int(meta.get("chunk_index", 0)),
                    "section_title": meta.get("section_title", ""),
                }
            )
        return hits

    def query(
        self, query_text: str, top_k: int = 5
    ) -> List[dict]:
        """Query the vector store for the most relevant chunks.

        Returns a list of dicts with keys:
          ``text``, ``source_file``, ``page_number``, ``chunk_index``,
          ``section_title``, ``score``.
        """
        results = self._collection.query(
            query_texts=[query_text],
            n_results=min(top_k, self._collection.count()),
        )

        hits: List[dict] = []
        if not results["ids"]:
            return hits

        for i in range(len(results["ids"][0])):
            meta = results["metadatas"][0][i] if results["metadatas"] else {}
            hits.append(
                {
                    "text": results["documents"][0][i],
                    "source_file": meta.get("source_file", ""),
                    "page_number": int(meta.get("page_number", 0)),
                    "chunk_index": int(meta.get("chunk_index", 0)),
                    "section_title": meta.get("section_title", ""),
                    "score": float(
                        results["distances"][0][i]
                        if results.get("distances")
                        else 0.0
                    ),
                }
            )
        return hits

    def count(self) -> int:
        return self._collection.count()

    def reset(self) -> None:
        """Delete all documents in the collection."""
        self._client.delete_collection(self._collection.name)
        self._collection = self._client.create_collection(
            name=self._collection.name,
            embedding_function=self._embedding_fn,
            metadata={"hnsw:space": "cosine"},
        )


_store: Optional[VectorStore] = None


def get_store() -> VectorStore:
    """Return the singleton VectorStore instance."""
    global _store
    if _store is None:
        _store = VectorStore()
    return _store
