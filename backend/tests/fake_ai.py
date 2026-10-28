"""Фейковый ИИ-сервис для тестов: реализует контракт 04 поверх httpx.MockTransport.

Настоящий клиент app.ai_client.AIClient (заголовок токена, повторы, журнал) работает без изменений,
подменяется только сетевой транспорт.
"""

import hashlib
import json
import math
import re

import httpx

TOKEN = "test-service-token"


def topsis(criteria: list[dict], alternatives: list[dict]) -> dict:
    """Эталонный TOPSIS по 01-domain.md §7 (для фейка и проверочного примера)."""
    crit = [c for c in criteria if c["weight"] > 0]
    total = sum(c["weight"] for c in crit)
    weights = {c["code"]: c["weight"] / total for c in crit}
    norms = {c["code"]: math.sqrt(sum(a["values"][c["code"]] ** 2 for a in alternatives)) for c in crit}
    r = {
        a["id"]: {c["code"]: (a["values"][c["code"]] / norms[c["code"]] if norms[c["code"]] else 0.0) for c in crit}
        for a in alternatives
    }
    v = {i: {k: weights[k] * x for k, x in row.items()} for i, row in r.items()}
    ideal, anti = {}, {}
    for c in crit:
        col = [v[i][c["code"]] for i in v]
        best, worst = (max(col), min(col)) if c["direction"] == "max" else (min(col), max(col))
        ideal[c["code"]], anti[c["code"]] = best, worst
    ranking = []
    for a in alternatives:
        i = a["id"]
        d_plus = math.sqrt(sum((v[i][k] - ideal[k]) ** 2 for k in ideal))
        d_minus = math.sqrt(sum((v[i][k] - anti[k]) ** 2 for k in anti))
        score = d_minus / (d_plus + d_minus) if d_plus + d_minus else 0.0
        contributions = {}
        for c in crit:
            k = c["code"]
            col = [r[j][k] for j in r]
            lo, hi = min(col), max(col)
            if hi - lo == 0:
                contributions[k] = 0.0
            elif c["direction"] == "max":
                contributions[k] = weights[k] * (r[i][k] - lo) / (hi - lo)
            else:
                contributions[k] = weights[k] * (hi - r[i][k]) / (hi - lo)
        ranking.append(
            {
                "id": i,
                "score": score,
                "normalized": r[i],
                "weighted": v[i],
                "contributions": contributions,
                "d_plus": d_plus,
                "d_minus": d_minus,
            }
        )
    ranking.sort(key=lambda x: (-x["score"], x["id"]))
    for n, item in enumerate(ranking, start=1):
        item["rank"] = n
    return {"method": "topsis", "weights": weights, "ranking": ranking, "ideal": ideal, "anti_ideal": anti}


def _words(text: str) -> set[str]:
    return {w[:5] for w in re.findall(r"[а-яёa-z]+", text.lower()) if len(w) > 3}


def _similarity(query: str, text: str) -> float:
    q, t = _words(query), _words(text)
    return len(q & t) / len(q) if q else 0.0


def _meta(operation: str, mode: str = "llm") -> dict:
    return {
        "operation": operation,
        "provider": "fake",
        "model": "fake-model",
        "mode": mode,
        "cached": False,
        "latency_ms": 5,
        "prompt_version": f"{operation}@1",
        "error": None,
    }


class FakeAIService:
    def __init__(self) -> None:
        self.down: set[str] = set()  # пути (или "all"), для которых сервис «недоступен»
        self.embeddings_mode = "embeddings"  # или "fallback"
        self.calls: list[str] = []
        self.requests: list[httpx.Request] = []
        self.parse_response: dict | None = None
        self.explain_mode = "llm"  # режим ответа /v1/explain

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    def handle(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.calls.append(path)
        self.requests.append(request)
        if "all" in self.down or path in self.down:
            raise httpx.ConnectError("fake: сервис недоступен", request=request)
        if path == "/v1/health":
            return httpx.Response(
                200,
                json={
                    "status": "ok",
                    "edition": "coursework",
                    "methods": ["topsis"],
                    "llm": {"provider": "fake", "model": "fake-llm", "available": True, "breaker": "closed"},
                    "embeddings": {
                        "provider": "fake",
                        "model": "fake-embed",
                        "available": True,
                        "breaker": "closed",
                        "dim": 8,
                    },
                },
            )
        if request.headers.get("X-Service-Token") != TOKEN:
            return httpx.Response(401, json={"detail": "Неверный токен", "code": "unauthorized"})
        body = json.loads(request.content or b"{}")
        if path == "/v1/rank":
            method = body.get("method", "topsis")
            if method not in RANKERS:
                return httpx.Response(400, json={"detail": "Метод недоступен", "code": "method_unavailable"})
            return httpx.Response(200, json=RANKERS[method](body["criteria"], body["alternatives"]))
        if path in DIPLOMA_HANDLERS:
            return DIPLOMA_HANDLERS[path](self, body)
        if path == "/v1/embed":
            vectors = []
            for item in body["items"]:
                digest = hashlib.sha256(item["text"].encode()).digest()
                raw = [b / 255 for b in digest[:8]]
                norm = math.sqrt(sum(x * x for x in raw)) or 1
                vectors.append(
                    {
                        "id": item["id"],
                        "vector": [x / norm for x in raw],
                        "source_hash": hashlib.sha256(item["text"].encode()).hexdigest(),
                    }
                )
            return httpx.Response(
                200,
                json={
                    "model": "bge-m3",
                    "dim": 8,
                    "vectors": vectors,
                    "failed": [],
                    "meta": _meta("embed", "embeddings"),
                },
            )
        if path == "/v1/match/groups":
            scores = []
            for group in body["groups"]:
                sims = sorted((_similarity(body["query"], i.get("text", "")) for i in group["items"]), reverse=True)
                top = sims[: body.get("top_k", 3)]
                scores.append({"id": group["id"], "score": sum(top) / len(top) if top else 0.0, "top_items": []})
            return httpx.Response(
                200,
                json={
                    "scores": scores,
                    "mode": self.embeddings_mode,
                    "meta": _meta("interest_match", self.embeddings_mode),
                },
            )
        if path == "/v1/match/items":
            scores = [
                {"id": i["id"], "similarity": _similarity(body["query"], i.get("text", ""))} for i in body["items"]
            ]
            return httpx.Response(
                200,
                json={
                    "scores": scores,
                    "mode": self.embeddings_mode,
                    "meta": _meta("attraction_match", self.embeddings_mode),
                },
            )
        if path == "/v1/profile/parse":
            return httpx.Response(
                200,
                json=self.parse_response
                or {
                    "draft": {
                        "constraints": {
                            "month": 5,
                            "nights": None,
                            "adults": None,
                            "children": 1,
                            "budget_usd": 2000,
                            "visa_free_only": True,
                            "max_flight_hours": None,
                            "preferred_climate": "warm",
                        },
                        "weights": {"beach": 5, "family_friendly": 5, "trip_cost": 4, "unknown_code": 5},
                        "interests_text": "море, пляж, отдых с ребёнком",
                        "interest_categories": ["beach", "family", "spaceships"],
                        "hotel": {"weights": {}, "min_stars": None, "amenities": ["pool", "helipad"]},
                    },
                    "recognized": [
                        "constraints.month",
                        "constraints.children",
                        "constraints.budget_usd",
                        "constraints.visa_free_only",
                        "weights.beach",
                    ],
                    "notes": ["«в мае» → месяц 5"],
                    "meta": _meta("parse_profile", "llm"),
                },
            )
        return httpx.Response(404, json={"detail": "Не найдено", "code": "not_found"})


# --- дипломная редакция (контракт 08): эталонные реализации для фейка ---

from tests.fake_ai_diploma import DIPLOMA_HANDLERS, RANKERS  # noqa: E402
