from pathlib import Path

from app.services.vector_store import ChromaVectorStore


def test_chroma_vector_store_upsert_and_query(tmp_path: Path) -> None:
    store = ChromaVectorStore(persist_path=str(tmp_path / "chroma-test"), collection_name="unit_test_chunks")
    store.clear_collection()
    store.upsert_chunks(
        [
            {
                "id": 1,
                "chunk_text": "Aspirin reduced fever in the study cohort.",
                "metadata": {"document_id": 1, "chunk_index": 0, "source_type": "pdf", "title": "trial"},
            },
            {
                "id": 2,
                "chunk_text": "The control arm reported no change in symptoms.",
                "metadata": {"document_id": 1, "chunk_index": 1, "source_type": "pdf", "title": "trial"},
            },
        ]
    )

    results = store.query("What reduced fever?", top_k=1)

    assert len(results) == 1
    assert results[0].chunk_id == 1
    assert results[0].vector_score >= 0
