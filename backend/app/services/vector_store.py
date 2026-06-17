from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

from app.core.config import settings
from app.services.embedding_service import embedding_service


@dataclass
class VectorQueryResult:
    chunk_id: int
    vector_score: float
    metadata: dict[str, Any]
    document_text: str


class VectorStoreProtocol(Protocol):
    def upsert_chunks(self, chunk_rows: list[dict[str, Any]]) -> None: ...

    def query(self, question: str, top_k: int) -> list[VectorQueryResult]: ...

    def delete_document_chunks(self, document_id: int) -> None: ...

    def clear_collection(self) -> None: ...

    def count(self) -> int: ...


class ChromaVectorStore:
    def __init__(self, persist_path: str | None = None, collection_name: str = "citescope_chunks") -> None:
        import chromadb
        from chromadb.config import Settings as ChromaClientSettings

        self._chromadb = chromadb
        self._client_settings = ChromaClientSettings(
            anonymized_telemetry=False,
            chroma_product_telemetry_impl="app.services.chroma_noop_telemetry.NoOpProductTelemetry",
            chroma_telemetry_impl="app.services.chroma_noop_telemetry.NoOpProductTelemetry",
        )
        self.persist_path = persist_path or str(settings.chroma_dir)
        self.collection_name = collection_name
        self.client = self._chromadb.PersistentClient(path=self.persist_path, settings=self._client_settings)
        self.collection = self.client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def upsert_chunks(self, chunk_rows: list[dict[str, Any]]) -> None:
        if not chunk_rows:
            return
        ids = [str(row["id"]) for row in chunk_rows]
        documents = [row["chunk_text"] for row in chunk_rows]
        metadatas = [self._sanitize_metadata(row["metadata"]) for row in chunk_rows]
        embeddings = embedding_service.embed_texts(documents)
        self.collection.upsert(ids=ids, documents=documents, metadatas=metadatas, embeddings=embeddings)

    def query(self, question: str, top_k: int) -> list[VectorQueryResult]:
        count = self.collection.count()
        if count == 0:
            return []

        query_embedding = embedding_service.embed_query(question)
        response = self.collection.query(
            query_embeddings=[query_embedding],
            n_results=min(top_k, count),
            include=["documents", "metadatas", "distances"],
        )
        ids = response.get("ids", [[]])[0]
        metadatas = response.get("metadatas", [[]])[0]
        documents = response.get("documents", [[]])[0]
        distances = response.get("distances", [[]])[0]

        return [
            VectorQueryResult(
                chunk_id=int(chunk_id),
                vector_score=round(max(0.0, 1.0 - float(distances[index])), 4),
                metadata=dict(metadatas[index] or {}),
                document_text=str(documents[index] or ""),
            )
            for index, chunk_id in enumerate(ids)
            if chunk_id is not None
        ]

    def delete_document_chunks(self, document_id: int) -> None:
        self.collection.delete(where={"document_id": document_id})

    def clear_collection(self) -> None:
        self.client.delete_collection(self.collection_name)
        self.collection = self.client.get_or_create_collection(
            name=self.collection_name,
            metadata={"hnsw:space": "cosine"},
        )

    def count(self) -> int:
        return self.collection.count()

    def _sanitize_metadata(self, metadata: dict[str, Any]) -> dict[str, Any]:
        sanitized: dict[str, Any] = {}
        for key, value in metadata.items():
            if value is None:
                continue
            if isinstance(value, (str, int, float, bool)):
                sanitized[key] = value
            else:
                sanitized[key] = str(value)
        return sanitized


class QdrantVectorStore:
    def __init__(
        self,
        *,
        host: str | None = None,
        port: int | None = None,
        collection_name: str | None = None,
        local_path: str | None = None,
        use_local_path: bool | None = None,
    ) -> None:
        from qdrant_client import QdrantClient

        self.collection_name = collection_name or settings.qdrant_collection
        resolved_use_local_path = settings.qdrant_use_local_path if use_local_path is None else use_local_path
        if resolved_use_local_path:
            self.client = QdrantClient(path=local_path or str(settings.qdrant_path))
        else:
            self.client = QdrantClient(host=host or settings.qdrant_host, port=port or settings.qdrant_port)
        self._ensure_collection()

    def _ensure_collection(self) -> None:
        from qdrant_client.http import models as qdrant_models

        collections = {item.name for item in self.client.get_collections().collections}
        if self.collection_name in collections:
            return
        vector_size = (
            settings.embedding_dimensions
            if settings.embedding_provider.lower() == "openai_compatible"
            else settings.hashing_dimensions
        )
        self.client.create_collection(
            collection_name=self.collection_name,
            vectors_config=qdrant_models.VectorParams(size=vector_size, distance=qdrant_models.Distance.COSINE),
        )

    def upsert_chunks(self, chunk_rows: list[dict[str, Any]]) -> None:
        if not chunk_rows:
            return
        from qdrant_client.http import models as qdrant_models

        documents = [row["chunk_text"] for row in chunk_rows]
        embeddings = embedding_service.embed_texts(documents)
        points = []
        for index, row in enumerate(chunk_rows):
            payload = self._sanitize_metadata(row["metadata"])
            payload["chunk_text"] = row["chunk_text"]
            points.append(
                qdrant_models.PointStruct(
                    id=int(row["id"]),
                    vector=embeddings[index],
                    payload=payload,
                )
            )
        self.client.upsert(collection_name=self.collection_name, points=points, wait=True)

    def query(self, question: str, top_k: int) -> list[VectorQueryResult]:
        query_embedding = embedding_service.embed_query(question)
        if hasattr(self.client, "query_points"):
            response = self.client.query_points(
                collection_name=self.collection_name,
                query=query_embedding,
                limit=top_k,
                with_payload=True,
            )
            points = response.points
        else:
            points = self.client.search(
                collection_name=self.collection_name,
                query_vector=query_embedding,
                limit=top_k,
                with_payload=True,
            )

        results: list[VectorQueryResult] = []
        for point in points:
            payload = dict(point.payload or {})
            results.append(
                VectorQueryResult(
                    chunk_id=int(point.id),
                    vector_score=round(float(point.score), 4),
                    metadata=payload,
                    document_text=str(payload.get("chunk_text", "")),
                )
            )
        return results

    def delete_document_chunks(self, document_id: int) -> None:
        from qdrant_client.http import models as qdrant_models

        self.client.delete(
            collection_name=self.collection_name,
            points_selector=qdrant_models.FilterSelector(
                filter=qdrant_models.Filter(
                    must=[qdrant_models.FieldCondition(key="document_id", match=qdrant_models.MatchValue(value=document_id))]
                )
            ),
            wait=True,
        )

    def clear_collection(self) -> None:
        self.client.delete_collection(self.collection_name)
        self._ensure_collection()

    def count(self) -> int:
        return self.client.count(collection_name=self.collection_name).count

    def _sanitize_metadata(self, metadata: dict[str, Any]) -> dict[str, Any]:
        sanitized: dict[str, Any] = {}
        for key, value in metadata.items():
            if value is None:
                continue
            if isinstance(value, (str, int, float, bool)):
                sanitized[key] = value
            else:
                sanitized[key] = str(value)
        return sanitized


class VectorStoreFacade:
    def __init__(self) -> None:
        provider = settings.vector_store_provider.lower()
        if provider == "qdrant":
            self.backend: VectorStoreProtocol = QdrantVectorStore()
        else:
            self.backend = ChromaVectorStore()

    def upsert_chunks(self, chunk_rows: list[dict[str, Any]]) -> None:
        self.backend.upsert_chunks(chunk_rows)

    def query(self, question: str, top_k: int) -> list[VectorQueryResult]:
        return self.backend.query(question, top_k)

    def delete_document_chunks(self, document_id: int) -> None:
        self.backend.delete_document_chunks(document_id)

    def clear_collection(self) -> None:
        self.backend.clear_collection()

    def count(self) -> int:
        return self.backend.count()


vector_store = VectorStoreFacade()
