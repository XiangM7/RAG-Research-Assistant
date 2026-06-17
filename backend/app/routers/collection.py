from __future__ import annotations

from fastapi import APIRouter

from app.services.vector_store import vector_store


router = APIRouter(prefix="/collection", tags=["collection"])


@router.post("/clear")
def clear_collection() -> dict[str, object]:
    vector_store.clear_collection()
    return {"status": "ok", "message": "Vector collection cleared."}
