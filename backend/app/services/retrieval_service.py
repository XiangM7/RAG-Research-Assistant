from __future__ import annotations

from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.chunk import Chunk
from app.models.document import Document
from app.services.reranker import rerank_chunks
from app.services.vector_store import vector_store


def retrieve_chunks(db: Session, question: str, top_k: int | None = None) -> list[dict[str, object]]:
    target_k = top_k or settings.retrieval_top_k
    raw_results = vector_store.query(question, max(target_k * 2, target_k))
    ids = [result.chunk_id for result in raw_results]
    if not ids:
        return []

    chunk_records = db.query(Chunk).join(Document).filter(Chunk.id.in_(ids)).all()
    chunk_map = {chunk.id: chunk for chunk in chunk_records}
    raw_result_map = {result.chunk_id: result for result in raw_results}

    retrieved: list[dict[str, object]] = []
    for index, chunk_id in enumerate(ids):
        chunk = chunk_map.get(chunk_id)
        if not chunk:
            continue
        raw_result = raw_result_map[chunk_id]
        retrieved.append(
            {
                "chunk_id": chunk.id,
                "document_id": chunk.document_id,
                "document_title": chunk.document.title,
                "chunk_text": chunk.chunk_text,
                "chunk_index": chunk.chunk_index,
                "page_number": chunk.page_number,
                "section_title": chunk.section_title,
                "score": round(raw_result.vector_score, 4),
                "vector_score": round(raw_result.vector_score, 4),
                "source_name": chunk.document.title,
                "url": chunk.document.source_path if chunk.document.source_type == "web" else None,
                "source_type": chunk.document.source_type,
                "source_path": chunk.document.source_path,
                "source_label": f"Source {index + 1}",
            }
        )
    return rerank_chunks(question, retrieved, top_k=target_k)
