from __future__ import annotations

from pathlib import Path

from sqlalchemy.orm import Session

from app.models.document import Document
from app.models.eval_case import EvalCase
from app.models.eval_result import EvalResult
from app.services.answer_service import answer_question
from app.services.retrieval_service import retrieve_chunks
from app.core.config import settings
from app.models.chunk import Chunk
from app.utils.text import cosine_like_overlap, keyword_label, safe_json_dumps, safe_json_loads, split_sentences


def ensure_eval_cases_for_document(db: Session, document: Document) -> None:
    existing = db.query(EvalCase).filter(EvalCase.expected_document_id == document.id).count()
    if existing > 0 or not document.chunks:
        return

    candidate_chunks = _pick_eval_chunks(document)
    for chunk in candidate_chunks:
        first_sentences = split_sentences(chunk.chunk_text)
        reference_answer = " ".join(first_sentences[:2]) if first_sentences else chunk.chunk_text[:240]
        page_numbers = [chunk.page_number] if chunk.page_number else []
        question = (
            f'What does "{document.title}" say about {keyword_label(chunk.chunk_text, limit=3)}?'
        )
        eval_case = EvalCase(
            question=question,
            reference_answer=reference_answer,
            expected_document_id=document.id,
            expected_page_numbers=safe_json_dumps(page_numbers),
            notes="Auto-generated from indexed content for baseline retrieval and citation checks.",
        )
        db.add(eval_case)
    db.commit()


def run_all_evals(db: Session) -> list[dict[str, object]]:
    ensure_sample_eval_cases(db)
    cases = db.query(EvalCase).order_by(EvalCase.created_at.asc()).all()
    results: list[dict[str, object]] = []

    for eval_case in cases:
        retrieved_chunks = retrieve_chunks(db, eval_case.question)
        answer = answer_question(eval_case.question, retrieved_chunks)
        expected_pages = _parse_pages(eval_case.expected_page_numbers)
        retrieved_ids = [int(chunk["chunk_id"]) for chunk in retrieved_chunks]

        retrieval_hit = _retrieval_hit(retrieved_chunks, eval_case.expected_document_id, expected_pages)
        citation_correct = _citation_correct(answer["citations"], eval_case.expected_document_id, expected_pages)
        answer_score = round(_answer_similarity(answer["answer"], eval_case.reference_answer), 3)
        faithfulness_score = round(_faithfulness_score(answer["answer"], retrieved_chunks), 3)
        answer_relevancy_score = round(_answer_similarity(answer["answer"], eval_case.question), 3)
        context_precision_score = round(_context_precision_score(retrieved_chunks, eval_case.expected_document_id), 3)
        context_recall_score = 1.0 if retrieval_hit else 0.0

        result_model = EvalResult(
            eval_case_id=eval_case.id,
            retrieved_chunk_ids=safe_json_dumps(retrieved_ids),
            answer_text=answer["answer"],
            citation_json=safe_json_dumps(answer["citations"]),
            retrieval_hit=retrieval_hit,
            citation_correct=citation_correct,
            answer_score=answer_score,
        )
        db.add(result_model)
        db.commit()
        db.refresh(result_model)

        results.append(
            {
                "id": result_model.id,
                "eval_case_id": eval_case.id,
                "question": eval_case.question,
                "reference_answer": eval_case.reference_answer,
                "expected_document_id": eval_case.expected_document_id,
                "expected_page_numbers": expected_pages,
                "retrieved_chunk_ids": retrieved_ids,
                "answer_text": result_model.answer_text,
                "citation_json": answer["citations"],
                "retrieval_hit": retrieval_hit,
                "citation_correct": citation_correct,
                "answer_score": answer_score,
                "faithfulness_score": faithfulness_score,
                "answer_relevancy_score": answer_relevancy_score,
                "context_precision_score": context_precision_score,
                "context_recall_score": context_recall_score,
                "created_at": result_model.created_at,
            }
        )

    return results


def list_eval_cases(db: Session) -> list[dict[str, object]]:
    cases = db.query(EvalCase).order_by(EvalCase.created_at.asc()).all()
    return [
        {
            "id": case.id,
            "question": case.question,
            "reference_answer": case.reference_answer,
            "expected_document_id": case.expected_document_id,
            "expected_page_numbers": _parse_pages(case.expected_page_numbers),
            "notes": case.notes,
            "created_at": case.created_at,
        }
        for case in cases
    ]


def list_eval_results(db: Session) -> list[dict[str, object]]:
    cases_by_id = {case.id: case for case in db.query(EvalCase).all()}
    results = db.query(EvalResult).order_by(EvalResult.created_at.desc()).all()

    payload = []
    for result in results:
        eval_case = cases_by_id.get(result.eval_case_id)
        expected_pages = _parse_pages(eval_case.expected_page_numbers if eval_case else "[]")
        retrieved_chunk_ids = [int(value) for value in safe_json_loads(result.retrieved_chunk_ids, [])]
        hydrated_retrieved_chunks = _hydrate_retrieved_chunks(db, retrieved_chunk_ids)
        payload.append(
            {
                "id": result.id,
                "eval_case_id": result.eval_case_id,
                "question": eval_case.question if eval_case else "Unknown eval case",
                "reference_answer": eval_case.reference_answer if eval_case else "",
                "expected_document_id": eval_case.expected_document_id if eval_case else None,
                "expected_page_numbers": expected_pages,
                "retrieved_chunk_ids": retrieved_chunk_ids,
                "answer_text": result.answer_text,
                "citation_json": safe_json_loads(result.citation_json, []),
                "retrieval_hit": result.retrieval_hit,
                "citation_correct": result.citation_correct,
                "answer_score": result.answer_score,
                "faithfulness_score": round(
                    _faithfulness_score(result.answer_text, hydrated_retrieved_chunks), 3
                ),
                "answer_relevancy_score": round(_answer_similarity(result.answer_text, eval_case.question if eval_case else ""), 3),
                "context_precision_score": round(
                    _context_precision_score(hydrated_retrieved_chunks, eval_case.expected_document_id if eval_case else None), 3
                )
                if eval_case
                else 0.0,
                "context_recall_score": 1.0 if result.retrieval_hit else 0.0,
                "created_at": result.created_at,
            }
        )
    return payload


def ensure_sample_eval_cases(db: Session) -> None:
    sample_path = Path(settings.sample_eval_questions_path)
    if not sample_path.exists():
        return

    sample_payload = safe_json_loads(sample_path.read_text(encoding="utf-8"), [])
    if not isinstance(sample_payload, list):
        return

    existing_questions = {question for (question,) in db.query(EvalCase.question).all()}
    documents = db.query(Document).all()

    for item in sample_payload:
        question = str(item.get("question", "")).strip()
        reference_answer = str(item.get("reference_answer", "")).strip()
        if not question or not reference_answer or question in existing_questions:
            continue

        expected_document_id = None
        title_contains = str(item.get("expected_document_title_contains", "")).strip().lower()
        if title_contains:
            matched_document = next(
                (document for document in documents if title_contains in document.title.lower()),
                None,
            )
            if matched_document:
                expected_document_id = matched_document.id

        eval_case = EvalCase(
            question=question,
            reference_answer=reference_answer,
            expected_document_id=expected_document_id,
            expected_page_numbers=safe_json_dumps(item.get("expected_page_numbers", [])),
            notes=str(item.get("notes", "") or "Loaded from evals/sample_eval_questions.json"),
        )
        db.add(eval_case)
    db.commit()


def _pick_eval_chunks(document: Document) -> list:
    if len(document.chunks) <= 3:
        return document.chunks
    mid_index = len(document.chunks) // 2
    selected = [document.chunks[0], document.chunks[mid_index], document.chunks[-1]]
    deduped = []
    seen_ids = set()
    for chunk in selected:
        if chunk.id in seen_ids:
            continue
        seen_ids.add(chunk.id)
        deduped.append(chunk)
    return deduped


def _parse_pages(raw_value: str) -> list[int]:
    parsed = safe_json_loads(raw_value, [])
    return [int(value) for value in parsed if value is not None]


def _retrieval_hit(
    retrieved_chunks: list[dict[str, object]],
    expected_document_id: int | None,
    expected_pages: list[int],
) -> bool:
    if expected_document_id is None:
        return False
    for chunk in retrieved_chunks:
        if int(chunk["document_id"]) != expected_document_id:
            continue
        if not expected_pages:
            return True
        if chunk["page_number"] in expected_pages:
            return True
    return False


def _citation_correct(citations: list[dict[str, object]], expected_document_id: int | None, expected_pages: list[int]) -> bool:
    if expected_document_id is None:
        return False
    for citation in citations:
        if int(citation["document_id"]) != expected_document_id:
            continue
        if not expected_pages:
            return True
        if citation.get("page_number") in expected_pages:
            return True
    return False


def _answer_similarity(left: str, right: str) -> float:
    left_tokens = set(token.lower() for token in left.split() if token)
    right_tokens = set(token.lower() for token in right.split() if token)
    if not left_tokens or not right_tokens:
        return 0.0
    return len(left_tokens & right_tokens) / len(left_tokens | right_tokens)


def _faithfulness_score(answer_text: str, retrieved_chunks: list[dict[str, object]]) -> float:
    if not retrieved_chunks:
        return 0.0
    reference_text = " ".join(
        chunk["chunk_text"] if isinstance(chunk, dict) and "chunk_text" in chunk else ""
        for chunk in retrieved_chunks
    ).strip()
    if not reference_text:
        return 0.0
    return cosine_like_overlap(answer_text, reference_text)


def _context_precision_score(retrieved_chunks: list[dict[str, object]], expected_document_id: int | None) -> float:
    if not retrieved_chunks:
        return 0.0
    if expected_document_id is None:
        return 0.0
    hits = sum(1 for chunk in retrieved_chunks if int(chunk["document_id"]) == expected_document_id)
    return hits / max(len(retrieved_chunks), 1)


def _hydrate_retrieved_chunks(db: Session, chunk_ids: list[int]) -> list[dict[str, object]]:
    if not chunk_ids:
        return []
    chunks = db.query(Chunk).join(Document).filter(Chunk.id.in_(chunk_ids)).all()
    return [
        {
            "chunk_id": chunk.id,
            "document_id": chunk.document_id,
            "chunk_text": chunk.chunk_text,
            "page_number": chunk.page_number,
        }
        for chunk in chunks
    ]
