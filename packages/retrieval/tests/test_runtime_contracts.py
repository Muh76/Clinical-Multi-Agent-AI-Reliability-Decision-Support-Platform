import sys
from unittest.mock import AsyncMock, Mock

import pytest
from clinical_ai_retrieval.embeddings import SentenceTransformerEmbeddingProvider
from clinical_ai_retrieval.ingestion import optional_int
from clinical_ai_retrieval.qdrant import QdrantVectorStore
from clinical_ai_retrieval.schemas import MetadataFilter
from httpx import Headers
from qdrant_client import AsyncQdrantClient
from qdrant_client.http import models
from qdrant_client.http.exceptions import UnexpectedResponse


def test_missing_embedding_dimension(monkeypatch: pytest.MonkeyPatch) -> None:
    module = Mock()
    module.SentenceTransformer.return_value.get_sentence_embedding_dimension.return_value = None
    monkeypatch.setitem(sys.modules, "sentence_transformers", module)
    with pytest.raises(ValueError, match="positive vector dimension"):
        SentenceTransformerEmbeddingProvider("synthetic")


def test_publication_year_conversion() -> None:
    assert optional_int("") is None
    assert optional_int("2024") == 2024
    with pytest.raises(ValueError, match="publication year"):
        optional_int({"year": 2024})


def make_store(monkeypatch: pytest.MonkeyPatch, client: object) -> QdrantVectorStore:
    monkeypatch.setattr("clinical_ai_retrieval.qdrant.AsyncQdrantClient", lambda **_: client)
    return QdrantVectorStore(url="http://localhost", collection_name="synthetic", vector_size=2)


async def test_vector_search_preserves_source(monkeypatch: pytest.MonkeyPatch) -> None:
    client = AsyncQdrantClient(":memory:")
    store = make_store(monkeypatch, client)
    try:
        await client.create_collection(
            collection_name="synthetic",
            vectors_config=models.VectorParams(size=2, distance=models.Distance.COSINE),
        )
        point = models.PointStruct(
            id=1,
            vector=[1.0, 0.0],
            payload={"source_type": "synthetic_protocol", "source_id": "synthetic-1"},
        )
        await client.upsert(collection_name="synthetic", points=[point])
        results = await store.search(query_vector=[1.0, 0.0], limit=1, filters=MetadataFilter())
        assert results[0].metadata.source_id == "synthetic-1"
    finally:
        await store.close()


async def test_legacy_server_search(monkeypatch: pytest.MonkeyPatch) -> None:
    client = Mock(spec=["query_points", "http"])
    client.query_points = AsyncMock(side_effect=UnexpectedResponse(404, "", b"", Headers()))
    request = AsyncMock(return_value=Mock(result=[]))
    client.http.client.request = request
    store = make_store(monkeypatch, client)
    filters = MetadataFilter(patient_id="synthetic-1")
    assert await store.search(query_vector=[1.0, 0.0], limit=2, filters=filters) == []
    assert request.await_args is not None
    assert request.await_args.kwargs["url"].endswith("/points/search")
    body = request.await_args.kwargs["json"]
    assert body["filter"]["must"][0]["match"]["value"] == "synthetic-1"
    assert body["limit"] == 2

    client.query_points.side_effect = UnexpectedResponse(403, "", b"", Headers())
    with pytest.raises(UnexpectedResponse):
        await store.search(query_vector=[1.0, 0.0], limit=2, filters=filters)
    request.assert_awaited_once()
