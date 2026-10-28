"""Попарные сравнения (МАИ): шаблон, сохранение, режим весов, ahp_inconsistent (контракт 08 §2)."""

import httpx
import pytest

from tests.diploma.conftest import make_profile, make_run
from tests.fake_ai import FakeAIService

# Согласованные матрицы (a_ij = w_i / w_j): группы 4:2:4:1, впечатления 4:2:2:1:4, отель 4:2:2:1:1.
CONSISTENT = [
    {"code": "groups", "items": ["cost", "climate", "impressions", "comfort"], "upper": [[2, 1, 4], [0.5, 2], [4]]},
    {"code": "cost", "upper": [[3]]},
    {"code": "climate", "upper": [[0.5]]},
    {"code": "impressions", "upper": [[2, 2, 4, 1], [1, 2, 0.5], [2, 0.5], [0.25]]},
    {"code": "comfort", "upper": [[2]]},
    {"code": "hotel", "upper": [[2, 2, 4, 4], [1, 2, 2], [2, 2], [1]]},
]
INCONSISTENT_GROUPS = {"code": "groups", "upper": [[9, 1 / 9, 9], [9, 1 / 9], [9]]}


def with_groups(groups: dict) -> list[dict]:
    return [groups, *CONSISTENT[1:]]


async def test_template_and_save(client: httpx.AsyncClient, tourist: dict, seeded, fake_ai: FakeAIService) -> None:
    pid = await make_profile(client, tourist)
    empty = (await client.get(f"/api/profiles/{pid}/ahp", headers=tourist)).json()
    assert empty["weight_mode"] == "direct" and empty["global_weights"] is None and empty["consistent"] is None
    assert [m["code"] for m in empty["matrices"]] == ["groups", "cost", "climate", "impressions", "comfort", "hotel"]
    assert all(m["upper"] is None for m in empty["matrices"])
    groups = empty["hierarchy"]["groups"]
    assert groups[0]["name"] == "Стоимость и дорога" and groups[0]["criteria"][0]["name"] == "Стоимость поездки"
    assert sum(len(g["criteria"]) for g in groups) == 11 and empty["matrices"][5]["required"] is False

    mode = await client.put(f"/api/profiles/{pid}/weight-mode", json={"mode": "ahp"}, headers=tourist)
    assert mode.status_code == 400 and mode.json()["code"] == "ahp_missing"

    resp = await client.put(f"/api/profiles/{pid}/ahp", json={"matrices": CONSISTENT}, headers=tourist)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["consistent"] is True and body["cr_max"] == pytest.approx(0, abs=1e-3)
    gw = body["global_weights"]
    assert sum(gw.values()) == pytest.approx(1, abs=1e-4)
    assert gw["trip_cost"] == pytest.approx(4 / 11 * 3 / 4, abs=1e-4)
    groups_matrix = body["matrices"][0]
    assert groups_matrix["weights"]["cost"] == pytest.approx(4 / 11, abs=1e-4)
    assert groups_matrix["upper"] == [[2, 1, 4], [0.5, 2], [4]] and groups_matrix["item_names"]["cost"]
    assert body["criteria"][0] == {
        "code": "trip_cost",
        "name": "Стоимость поездки",
        "group": "cost",
        "weight": gw["trip_cost"],
    }
    assert (await client.get(f"/api/profiles/{pid}/ahp", headers=tourist)).json() == body


async def test_ahp_weights_in_recommendation(client: httpx.AsyncClient, tourist: dict, seeded) -> None:
    pid = await make_profile(client, tourist)
    gw = (await client.put(f"/api/profiles/{pid}/ahp", json={"matrices": CONSISTENT}, headers=tourist)).json()[
        "global_weights"
    ]
    assert (await client.put(f"/api/profiles/{pid}/weight-mode", json={"mode": "ahp"}, headers=tourist)).json() == {
        "profile_id": pid,
        "weight_mode": "ahp",
    }
    run = await make_run(client, tourist, pid)
    weights = {c["code"]: c["weight"] for c in run["criteria"]}
    # nightlife в оценках 0–5 равен 0, но в МАИ имеет вес — участвует в подборе.
    assert "nightlife" in weights
    for code, value in weights.items():
        assert value == pytest.approx(gw[code], abs=2e-4)

    # Уровень 2 — веса отеля из матрицы отеля.
    antalya = next(r["city"]["id"] for r in run["results"] if r["city"]["name"] == "Анталья")
    level2 = (await client.post(f"/api/recommendations/{run['run_id']}/cities/{antalya}", headers=tourist)).json()
    hotel = {c["code"]: c["weight"] for c in level2["hotel_criteria"]}
    assert hotel["price_per_night"] == pytest.approx(4 / 10, abs=1e-3)
    assert hotel["distance_center"] == pytest.approx(1 / 10, abs=1e-3)

    # Обратно к оценкам 0–5.
    await client.put(f"/api/profiles/{pid}/weight-mode", json={"mode": "direct"}, headers=tourist)
    direct = await make_run(client, tourist, pid)
    assert "nightlife" not in {c["code"] for c in direct["criteria"]}


async def test_inconsistent(client: httpx.AsyncClient, tourist: dict, seeded) -> None:
    pid = await make_profile(client, tourist)
    await client.put(f"/api/profiles/{pid}/ahp", json={"matrices": CONSISTENT}, headers=tourist)
    await client.put(f"/api/profiles/{pid}/weight-mode", json={"mode": "ahp"}, headers=tourist)
    resp = await client.put(
        f"/api/profiles/{pid}/ahp", json={"matrices": with_groups(INCONSISTENT_GROUPS)}, headers=tourist
    )
    body = resp.json()
    assert resp.status_code == 200 and body["consistent"] is False and body["cr_max"] > 0.1
    groups = body["matrices"][0]
    assert groups["consistent"] is False and groups["cr"] > 0.1
    s = groups["suggestion"]
    assert s["row"] in groups["items"] and s["row_name"] and s["recommended"] > 0
    run = await client.post("/api/recommendations", json={"profile_id": pid}, headers=tourist)
    assert run.status_code == 400
    assert run.json() == {
        "detail": "Попарные сравнения несогласованы — исправьте отмеченные пары",
        "code": "ahp_inconsistent",
        "fields": None,
    }


async def test_validation(client: httpx.AsyncClient, tourist: dict, seeded) -> None:
    pid = await make_profile(client, tourist)
    url = f"/api/profiles/{pid}/ahp"
    bad_value = await client.put(
        url, json={"matrices": with_groups({"code": "groups", "upper": [[7.5, 1, 1], [1, 1], [1]]})}, headers=tourist
    )
    assert bad_value.status_code == 422
    assert bad_value.json()["fields"] == {"matrices.0.upper.0.0": "Значение должно быть по шкале Саати (1/9 … 1 … 9)"}
    bad_shape = await client.put(
        url, json={"matrices": with_groups({"code": "groups", "upper": [[1, 1], [1]]})}, headers=tourist
    )
    assert bad_shape.json()["fields"]["matrices.0.upper"] == "Ожидается верхний треугольник матрицы 4×4"
    bad_items = await client.put(
        url,
        json={
            "matrices": with_groups(
                {
                    "code": "groups",
                    "items": ["climate", "cost", "impressions", "comfort"],
                    "upper": [[1, 1, 1], [1, 1], [1]],
                }
            )
        },
        headers=tourist,
    )
    assert "matrices.0.items" in bad_items.json()["fields"]
    missing = await client.put(url, json={"matrices": CONSISTENT[:2]}, headers=tourist)
    assert missing.status_code == 422 and "Не заполнены матрицы" in missing.json()["fields"]["matrices"]
    mode = await client.put(f"/api/profiles/{pid}/weight-mode", json={"mode": "manual"}, headers=tourist)
    assert mode.status_code == 422
    other = await client.post(
        "/api/auth/register", json={"email": "o@example.by", "password": "Secret123", "full_name": "Другой"}
    )
    foreign = await client.get(url, headers={"Authorization": f"Bearer {other.json()['access_token']}"})
    assert foreign.status_code == 404
