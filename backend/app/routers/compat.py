from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.session import get_db
from app.models.document import Document
from app.models.query_log import QueryLog
from app.schemas.chat import ChatRequest, ChatResponse
from app.schemas.document import DocumentResponse, WebDocumentCreate
from app.services.document_service import create_uploaded_document, create_web_document, index_document
from app.services.rag_pipeline import run_rag_pipeline
from app.utils.text import safe_json_dumps


router = APIRouter(tags=["compat"])


@router.get("/")
def root() -> dict[str, str]:
    return {"status": "ok", "app": settings.app_name}


@router.post("/ingest/pdf", response_model=DocumentResponse)
def ingest_pdf(file: UploadFile = File(...), db: Session = Depends(get_db)) -> DocumentResponse:
    document = create_uploaded_document(db, file, settings.uploads_dir)
    document = index_document(db, document)
    return DocumentResponse.model_validate(
        {
            "id": document.id,
            "title": document.title,
            "source_type": document.source_type,
            "source_path": document.source_path,
            "status": document.status,
            "created_at": document.created_at,
            "chunk_count": len(document.chunks),
        }
    )


@router.post("/ingest/url", response_model=DocumentResponse)
def ingest_url(payload: WebDocumentCreate, db: Session = Depends(get_db)) -> DocumentResponse:
    document = create_web_document(db, payload.url)
    document = index_document(db, document)
    return DocumentResponse.model_validate(
        {
            "id": document.id,
            "title": document.title,
            "source_type": document.source_type,
            "source_path": document.source_path,
            "status": document.status,
            "created_at": document.created_at,
            "chunk_count": len(document.chunks),
        }
    )


@router.post("/ask", response_model=ChatResponse)
def ask(payload: ChatRequest, db: Session = Depends(get_db)) -> ChatResponse:
    indexed_count = db.query(Document).filter(Document.status == "indexed").count()
    if indexed_count == 0:
        raise HTTPException(status_code=400, detail="Index at least one source before asking questions.")

    result = run_rag_pipeline(db, payload.question, payload.top_k or settings.retrieval_top_k)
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
