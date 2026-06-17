from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class ChatRequest(BaseModel):
    question: str = Field(min_length=3)
    top_k: int | None = Field(default=None, ge=1, le=10)


class CitationSchema(BaseModel):
    chunk_id: int
    document_id: int
    document_title: str
    page_number: int | None = None
    source_type: str
    source_path: str
    source_name: str | None = None
    url: str | None = None
    source_label: str | None = None


class RetrievedChunkSchema(BaseModel):
    chunk_id: int
    document_id: int
    document_title: str
    chunk_text: str
    chunk_index: int
    page_number: int | None = None
    section_title: str | None = None
    score: float
    vector_score: float | None = None
    rerank_score: float | None = None
    source_type: str
    source_path: str
    source_name: str | None = None
    url: str | None = None
    source_label: str | None = None


class TokenUsageSchema(BaseModel):
    prompt_tokens_estimate: int
    completion_tokens_estimate: int
    embedding_tokens_estimate: int
    total_tokens_estimate: int
    estimated_cost_usd: float


class ChatResponse(BaseModel):
    answer: str
    citations: list[CitationSchema]
    retrieved_chunks: list[RetrievedChunkSchema]
    token_usage: TokenUsageSchema
    query_log_id: int
    created_at: datetime


class QueryLogSchema(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    question: str
    answer_text: str
    created_at: datetime
