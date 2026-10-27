"""Эндпоинты /v1/embed, /v1/match/groups, /v1/match/items."""

from __future__ import annotations

import numpy as np
import pytest

from app.services.matching import cosine_similarities, top_k_mean
from tests.conftest import FakeEmbedder

Q = "замки и пиво"
QV = [1.0, 0.0, 0.0, 0.0]


def vec(*xs: float) -> list[float]:
    return list(xs)


@pytest.fixture
def emb() -> FakeEmbedder:
    return FakeEmbedder(mapping={Q: QV, "текст замка": [0.8, 0.6, 0, 0]}, dim=4)


def test_cosine_and_topk() -> None:
    q = np.array([1.0, 0.0])
    v = np.array([[1.0, 0.0], [0.0, 1.0], [-1.0, 0.0], [3.0, 3.0]])
    sims = cosine_similarities(q, v)
    assert sims == pytest.approx([1.0, 0.0, 0.0, 0.7071], abs=1e-4)  # отрицательный cos → 0
    assert top_k_mean([0.9, 0.1, 0.5, 0.7], 3) == pytest.approx(0.7)
    assert top_k_mean([0.4], 3) == pytest.approx(0.4)
    assert top_k_mean([], 3) == 0.0


def test_match_groups_embeddings(make_client, auth, emb) -> None:
    c = make_client(embedder=emb, embed_dim=4)
    req = {
        "query": Q,
        "top_k": 2,
        "groups": [
            {"id": 5, "items": [
                {"id": 101, "vector": vec(1, 0, 0, 0)},
                {"id": 102, "vector": vec(0, 1, 0, 0)},
                {"id": 103, "vector": vec(0.6, 0.8, 0, 0)},
            ]},
            {"id": 7, "items": [{"id": 201, "text": "текст замка"}]},
            {"id": 9, "items": []},
        ],
    }
    r = c.post("/v1/match/groups", json=req, headers=auth)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["mode"] == "embeddings" and body["meta"]["mode"] == "embeddings"
    assert body["meta"]["operation"] == "match_groups" and body["meta"]["model"] == "fake-embed"
    scores = {s["id"]: s for s in body["scores"]}
    assert scores[5]["score"] == pytest.approx((1.0 + 0.6) / 2, abs=1e-4)
    assert [t["id"] for t in scores[5]["top_items"]] == [101, 103]
    assert scores[7]["score"] == pytest.approx(0.8, abs=1e-4)  # вектор посчитан на лету по тексту
    assert scores[9] == {"id": 9, "score": 0.0, "top_items": []}
    # Запрос и текст без вектора векторизованы одним пакетом.
    assert emb.calls == [[Q, "текст замка"]]


def test_match_items_embeddings_and_cache(make_client, auth, emb) -> None:
    c = make_client(embedder=emb, embed_dim=4)
    req = {"query": Q, "items": [{"id": 1, "vector": vec(0, 0, 1, 0)}, {"id": 2, "vector": vec(1, 1, 0, 0)}]}
    body = c.post("/v1/match/items", json=req, headers=auth).json()
    assert body["scores"] == [{"id": 1, "similarity": 0.0}, {"id": 2, "similarity": pytest.approx(0.7071, abs=1e-4)}]
    assert body["meta"]["cached"] is False
    body2 = c.post("/v1/match/items", json=req, headers=auth).json()
    assert body2["meta"]["cached"] is True
    assert len(emb.calls) == 1  # вектор запроса взят из кэша


def test_match_dimension_mismatch_422(make_client, auth, emb) -> None:
    c = make_client(embedder=emb)
    req = {"query": Q, "items": [{"id": 1, "vector": [1.0, 0.0]}]}
    r = c.post("/v1/match/items", json=req, headers=auth)
    assert r.status_code == 422 and "Размерность" in r.json()["detail"]


def test_match_item_without_vector_and_text_422(client, auth) -> None:
    r = client.post("/v1/match/items", json={"query": "x", "items": [{"id": 1}]}, headers=auth)
    assert r.status_code == 422


def test_match_fallback_when_embeddings_down(make_client, auth) -> None:
    c = make_client(embedder=FakeEmbedder(fail=True))
    req = {
        "query": "музеи и картины",
        "items": [
            {"id": 1, "vector": [0.1] * 16, "text": "Музей Прадо. Галерея картин Веласкеса"},
            {"id": 2, "text": "Пляж Барселонета. Песчаный городской пляж"},
            {"id": 3, "vector": [0.1] * 16},
        ],
    }
    body = c.post("/v1/match/items", json=req, headers=auth).json()
    assert body["mode"] == "fallback" and body["meta"]["mode"] == "fallback"
    assert "недоступны" in body["meta"]["error"]
    sims = {s["id"]: s["similarity"] for s in body["scores"]}
    assert sims[1] > sims[2] and sims[3] == 0.0


def test_match_groups_fallback(make_client, auth) -> None:
    c = make_client(embedder=FakeEmbedder(fail=True))
    req = {"query": "горы и природа", "groups": [
        {"id": 1, "items": [{"id": 11, "text": "Национальный парк в горах, водопады и озёра"}]},
        {"id": 2, "items": [{"id": 21, "text": "Ночной клуб в центре города"}]},
    ]}
    body = c.post("/v1/match/groups", json=req, headers=auth).json()
    scores = {s["id"]: s["score"] for s in body["scores"]}
    assert body["mode"] == "fallback" and scores[1] > scores[2]


def test_embed_endpoint(make_client, auth, emb) -> None:
    c = make_client(embedder=emb, embed_dim=4)
    req = {"items": [{"id": "a:1", "text": Q}, {"id": "a:2", "text": "  "}]}
    body = c.post("/v1/embed", json=req, headers=auth).json()
    assert body["model"] == "fake-embed" and body["dim"] == 4
    assert [v["id"] for v in body["vectors"]] == ["a:1"]
    v = np.array(body["vectors"][0]["vector"])
    assert np.linalg.norm(v) == pytest.approx(1.0, abs=1e-5)
    assert len(body["vectors"][0]["source_hash"]) == 64
    assert body["failed"] == [{"id": "a:2", "reason": "Пустой текст"}]
    assert body["meta"]["operation"] == "embed" and body["meta"]["mode"] == "embeddings"


def test_embed_unavailable_503(make_client, auth) -> None:
    c = make_client(embedder=FakeEmbedder(fail=True))
    r = c.post("/v1/embed", json={"items": [{"id": 1, "text": "x"}]}, headers=auth)
    assert r.status_code == 503 and r.json()["code"] == "embeddings_unavailable"


def test_embed_batch_limit_422(client, auth) -> None:
    items = [{"id": i, "text": f"t{i}"} for i in range(65)]
    r = client.post("/v1/embed", json={"items": items}, headers=auth)
    assert r.status_code == 422 and r.json()["code"] == "validation_error"


def test_embed_breaker_opens(make_client, auth) -> None:
    emb = FakeEmbedder(fail=True)
    c = make_client(embedder=emb)
    for i in range(4):
        c.post("/v1/embed", json={"items": [{"id": 1, "text": f"x{i}"}]}, headers=auth)
    assert len(emb.calls) == 3
    assert c.get("/v1/health").json()["embeddings"]["breaker"] == "open"
