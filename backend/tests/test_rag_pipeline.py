from app.services.rag_pipeline import run_rag_pipeline


def test_rag_pipeline_returns_grounded_answer(monkeypatch) -> None:
    def fake_retrieve_chunks(db, question: str, top_k: int):
        return [
            {
                "chunk_id": 11,
                "document_id": 3,
                "document_title": "trial-report",
                "chunk_text": "Aspirin reduced fever in 68 percent of participants.",
                "chunk_index": 0,
                "page_number": 2,
                "section_title": "Results",
                "score": 0.84,
                "vector_score": 0.84,
                "rerank_score": 0.9,
                "source_type": "pdf",
                "source_path": "/tmp/trial-report.pdf",
                "source_name": "trial-report",
                "url": None,
                "source_label": "Source 1",
            }
        ]

    monkeypatch.setattr("app.services.rag_pipeline.retrieve_chunks", fake_retrieve_chunks)

    result = run_rag_pipeline(db=None, question="What reduced fever?", top_k=3)

    assert "Source 1" in result["answer"]
    assert result["citations"][0]["page_number"] == 2
    assert result["token_usage"]["total_tokens_estimate"] > 0
