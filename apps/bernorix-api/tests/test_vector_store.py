import uuid

from app.services import vector_store
from app.services.chunker import Chunk


def test_get_chunks_by_source_uses_exact_paper_id(monkeypatch):
    monkeypatch.setattr(vector_store, "ensure_bucket", lambda: False)

    store = vector_store.VectorStore(
        collection_name=f"test_exact_paper_id_{uuid.uuid4().hex}"
    )
    store.add_chunks(
        [
            Chunk(
                text="Paper A text",
                source_file="/tmp/shared.pdf",
                page_number=1,
                chunk_index=0,
                paper_id="paper-a",
            ),
            Chunk(
                text="Paper AB text",
                source_file="/tmp/shared.pdf",
                page_number=1,
                chunk_index=1,
                paper_id="paper-ab",
            ),
        ]
    )

    hits = store.get_chunks_by_source("paper-a")

    assert len(hits) == 1
    assert hits[0]["paper_id"] == "paper-a"
    assert hits[0]["text"] == "Paper A text"
    assert store.get_chunks_by_source("paper") == []
