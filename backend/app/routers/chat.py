from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.document import Document
from app.models.query_log import QueryLog
from app.schemas.chat import ChatRequest, ChatResponse
from app.services.rag_pipeline import run_rag_pipeline
from app.utils.text import safe_json_dumps


router = APIRouter(prefix="/chat", tags=["chat"])


@router.post("/ask", response_model=ChatResponse)
def ask_question(payload: ChatRequest, db: Session = Depends(get_db)) -> ChatResponse:
    indexed_count = db.query(Document).filter(Document.status == "indexed").count()
    if indexed_count == 0:
        raise HTTPException(status_code=400, detail="Index at least one source before asking questions.")

    result = run_rag_pipeline(db, payload.question, payload.top_k or 5)

    query_log = QueryLog(
        question=payload.question,
        retrieved_chunk_ids=safe_json_dumps([chunk["chunk_id"] for chunk in result["retrieved_chunks"]]),
        answer_text=result["answer"],
        citation_json=safe_json_dumps(result["citations"]),
    )
    db.add(query_log)
    db.commit()
    db.refresh(query_log)

    return ChatResponse(
        answer=result["answer"],
        citations=result["citations"],
        retrieved_chunks=result["retrieved_chunks"],
        token_usage=result["token_usage"],
        query_log_id=query_log.id,
        created_at=query_log.created_at or datetime.utcnow(),
    )
