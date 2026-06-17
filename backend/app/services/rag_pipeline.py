from __future__ import annotations

from sqlalchemy.orm import Session

from app.services.answer_service import answer_question
from app.services.retrieval_service import retrieve_chunks


def run_rag_pipeline(db: Session, question: str, top_k: int) -> dict[str, object]:
    retrieved_chunks = retrieve_chunks(db, question, top_k)
    answer_payload = answer_question(question, retrieved_chunks)
    return {
        "answer": answer_payload["answer"],
        "citations": answer_payload["citations"],
        "retrieved_chunks": retrieved_chunks,
        "token_usage": answer_payload["token_usage"],
    }
