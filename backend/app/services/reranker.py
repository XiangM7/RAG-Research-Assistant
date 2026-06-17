from __future__ import annotations

from app.utils.text import content_tokens, cosine_like_overlap


def rerank_chunks(question: str, chunks: list[dict[str, object]], top_k: int) -> list[dict[str, object]]:
    question_terms = set(content_tokens(question))
    reranked: list[dict[str, object]] = []

    for chunk in chunks:
        chunk_text = str(chunk["chunk_text"])
        chunk_terms = set(content_tokens(chunk_text))
        lexical_overlap = len(question_terms & chunk_terms) / max(len(question_terms), 1)
        semantic_overlap = cosine_like_overlap(question, chunk_text)
        vector_score = float(chunk.get("vector_score", chunk.get("score", 0.0)))
        rerank_score = vector_score * 0.45 + lexical_overlap * 0.35 + semantic_overlap * 0.20

        reranked_chunk = {**chunk}
        reranked_chunk["vector_score"] = round(vector_score, 4)
        reranked_chunk["rerank_score"] = round(rerank_score, 4)
        reranked_chunk["score"] = round(rerank_score, 4)
        reranked.append(reranked_chunk)

    reranked.sort(
        key=lambda item: (
            float(item.get("rerank_score", 0.0)),
            float(item.get("vector_score", 0.0)),
            -int(item.get("chunk_index", 0)),
        ),
        reverse=True,
    )
    return reranked[:top_k]
