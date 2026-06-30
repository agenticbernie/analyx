"""In-memory vector store with R2 metadata persistence.

ChromaDB runs in-memory for fast queries. Collection metadata
(documents, IDs, metadata dicts) is persisted to Cloudflare R2
as JSON so that it survives Render deploys. On startup the index
is rebuilt from R2 (embeddings are recomputed in memory).
"""

import json
import logging
import os
from typing import List, Optional

import chromadb
from chromadb.api.types import EmbeddingFunction

from .chunker import Chunk
from .embedding import NGramEmbeddingFunction
from .r2_client import (
    download_fileobj,
    ensure_bucket,
    list_objects,
    upload_fileobj,
)

logger = logging.getLogger(__name__)

_DEFAULT_COLLECTION = "bernorix_papers"
_R2_METADATA_PREFIX = "chroma_metadata"
_R2_BUCKET_READY: bool = False


def _metadata_key(collection_name: str) -> str:
    return f"{_R2_METADATA_PREFIX}/{collection_name}.json"


class VectorStore:
    """In-memory vector store backed by R2 for metadata persistence.

    On init, attempts to restore collection data from R2.
    Every mutation persists the metadata JSON back to R2.
    ChromaDB itself runs entirely in-memory.
    """

    def __init__(
        self,
        collection_name: str = _DEFAULT_COLLECTION,
        embedding_function: Optional[EmbeddingFunction] = None,
    ) -> None:
        global _R2_BUCKET_READY
        if not _R2_BUCKET_READY:
            _R2_BUCKET_READY = ensure_bucket()

        self._collection_name = collection_name
        self._embedding_fn = embedding_function or NGramEmbeddingFunction()

        # In-memory ChromaDB client (no persistence to disk).
        self._client = chromadb.Client(
            settings=chromadb.config.Settings(
                anonymized_telemetry=False,
                allow_reset=True,
            ),
        )
        self._collection = self._client.get_or_create_collection(
            name=collection_name,
            embedding_function=self._embedding_fn,
            metadata={"hnsw:space": "cosine"},
        )

        # Restore from R2 if available.
        self._restore_from_r2()

    # ── R2 persistence ────────────────────────────────────────────

    def _restore_from_r2(self) -> None:
        """Download collection metadata from R2 and re-populate the in-memory index."""
        if not _R2_BUCKET_READY:
            return
        key = _metadata_key(self._collection_name)
        raw = download_fileobj(key)
        if raw is None:
            logger.info("No R2 metadata found at %s — starting fresh", key)
            return
        try:
            data = json.loads(raw)
            chunks = data.get("chunks", [])
            if not chunks:
                return
            ids = [c["id"] for c in chunks]
            texts = [c["text"] for c in chunks]
            metadatas = [c["metadata"] for c in chunks]

            # ChromaDB does not support bulk add into an empty collection
            # with explicit IDs if the collection was just created.
            # We delete the auto-created one and re-add.
            self._client.delete_collection(self._collection_name)
            self._collection = self._client.create_collection(
                name=self._collection_name,
                embedding_function=self._embedding_fn,
                metadata={"hnsw:space": "cosine"},
            )
            self._collection.add(
                documents=texts,
                ids=ids,
                metadatas=metadatas,
            )
            logger.info(
                "Restored %d chunks from R2 metadata (%s)", len(chunks), key
            )
        except Exception as exc:
            logger.exception("Failed to restore vector store from R2: %s", exc)

    def _persist_to_r2(self) -> None:
        """Export the current collection metadata to R2 as JSON."""
        if not _R2_BUCKET_READY:
            return
        try:
            # Retrieve all documents from the in-memory collection.
            all_data = self._collection.get()
            ids = all_data.get("ids", [])
            documents = all_data.get("documents", [])
            metadatas = all_data.get("metadatas", []) or [{}] * len(ids)

            chunks = []
            for i, doc_id in enumerate(ids):
                chunks.append(
                    {
                        "id": doc_id,
                        "text": documents[i] if i < len(documents) else "",
                        "metadata": metadatas[i] if i < len(metadatas) else {},
                    }
                )

            payload = {
                "collection_name": self._collection_name,
                "chunks": chunks,
            }
            raw = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            key = _metadata_key(self._collection_name)
            ok = upload_fileobj(raw, key)
            if ok:
                logger.info("Persisted %d chunks to R2 (%s)", len(chunks), key)
            else:
                logger.error("Failed to persist vector store metadata to R2")
        except Exception as exc:
            logger.exception("Failed to persist vector store to R2: %s", exc)

    # ── Properties ────────────────────────────────────────────────

    @property
    def collection(self):
        return self._collection

    @property
    def is_healthy(self) -> bool:
        """Check that the in-memory collection is accessible and R2 is reachable."""
        try:
            _ = self._collection.count()
            return _R2_BUCKET_READY or ensure_bucket()
        except Exception:
            return False

    # ── Mutations ─────────────────────────────────────────────────

    def add_chunks(self, chunks: List[Chunk]) -> int:
        """Add a list of chunks to the vector store.

        Automatically persists updated metadata to R2 after indexing.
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
                    "paper_id": chunk.paper_id or "",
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

        # Persist to R2 after mutation.
        self._persist_to_r2()

        return len(chunks)

    # ── Reads ─────────────────────────────────────────────────────

    def get_chunks_by_source(self, paper_id: str) -> List[dict]:
        """Retrieve all chunks whose ``paper_id`` metadata exactly matches.

        The method name is kept for existing call sites, but lookup no longer
        depends on substring matching against ``source_file``.

        Returns a list of dicts with keys ``id``, ``text``, ``source_file``,
        ``paper_id``, ``page_number``, ``chunk_index``, ``section_title``.
        """
        try:
            all_data = self._collection.get()
        except Exception as exc:
            logger.exception("Failed to fetch all chunks: %s", exc)
            return []

        if not all_data or not all_data.get("ids"):
            return []

        hits: List[dict] = []
        ids = all_data["ids"]
        documents = all_data.get("documents", [])
        metadatas = all_data.get("metadatas", [])

        for i, doc_id in enumerate(ids):
            meta = metadatas[i] if i < len(metadatas) else {}
            chunk_paper_id = meta.get("paper_id", "")
            sf = meta.get("source_file", "")
            if chunk_paper_id == paper_id:
                hits.append(
                    {
                        "id": doc_id,
                        "text": documents[i] if i < len(documents) else "",
                        "paper_id": chunk_paper_id,
                        "source_file": sf,
                        "page_number": int(meta.get("page_number", 0)),
                        "chunk_index": int(meta.get("chunk_index", 0)),
                        "section_title": meta.get("section_title", ""),
                    }
                )
        return hits

    def query(self, query_text: str, top_k: int = 5) -> List[dict]:
        """Query the vector store for the most relevant chunks."""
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
                    "paper_id": meta.get("paper_id", ""),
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
        """Delete all documents in the collection and remove R2 metadata."""
        self._client.delete_collection(self._collection.name)
        self._collection = self._client.create_collection(
            name=self._collection.name,
            embedding_function=self._embedding_fn,
            metadata={"hnsw:space": "cosine"},
        )
        # Remove persisted metadata from R2.
        if _R2_BUCKET_READY:
            key = _metadata_key(self._collection_name)
            from .r2_client import delete_object as r2_delete

            r2_delete(key)
            logger.info("Reset: cleared in-memory collection and R2 metadata")


_store: Optional[VectorStore] = None


def get_store() -> VectorStore:
    """Return the singleton VectorStore instance."""
    global _store
    if _store is None:
        _store = VectorStore()
    return _store
