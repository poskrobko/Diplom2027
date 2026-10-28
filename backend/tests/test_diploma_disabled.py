"""Курсовая редакция: дипломные функции выключены — их эндпоинтов нет (404), ответы без новых полей."""

import httpx
import pytest

from tests.conftest import profile_payload

DIPLOMA_ENDPOINTS = [
    ("get", "/api/recommendations/{run}/methods/saw"),
    ("get", "/api/recommendations/{run}/sensitivity"),
    ("post", "/api/recommendations/{run}/what-if"),
    ("post", "/api/recommendations/{run}/explanation"),
    ("post", "/api/recommendations/{run}/cities/{city}/route"),
    ("get", "/api/profiles/{profile}/ahp"),
    ("put", "/api/profiles/{profile}/ahp"),
    ("put", "/api/profiles/{profile}/weight-mode"),
    ("get", "/api/profiles/{profile}/versions"),
    ("post", "/api/profiles/{profile}/duplicate"),
    ("post", "/api/profiles/{profile}/apply-suggestion"),
    ("put", "/api/selections/{selection}/rating"),
    ("get", "/api/kb/import/jobs"),
    ("get", "/api/kb/import/template?entity=hotels"),
    ("post", "/api/kb/import?entity=hotels"),
    ("get", "/api/kb/osm/search?q=музей"),
    ("get", "/api/kb/completeness"),
]


async def test_diploma_endpoints_absent(client: httpx.AsyncClient, tourist: dict, expert: dict, seeded) -> None:
    profile = (await client.post("/api/profiles", json=profile_payload(), headers=tourist)).json()["id"]
    run = (await client.post("/api/recommendations", json={"profile_id": profile}, headers=tourist)).json()
    assert {"methods", "consensus", "agreement"}.isdisjoint(run)
    city = run["results"][0]["city"]["id"]
    sel = (
        await client.post("/api/selections", json={"run_id": run["run_id"], "city_id": city}, headers=tourist)
    ).json()
    assert "route" not in sel and "rating" not in sel
    ids = {"run": run["run_id"], "city": city, "profile": profile, "selection": sel["id"]}
    for method, template in DIPLOMA_ENDPOINTS:
        url = template.format(**ids)
        headers = expert if "/kb/" in url else tourist
        resp = await client.request(method.upper(), url, headers=headers, json={} if method != "get" else None)
        assert resp.status_code in {404, 405}, (url, resp.status_code)
        if resp.status_code == 404:
            assert resp.json()["code"] == "not_found"
    # /selections/compare в курсовой попадает в шаблон /selections/{id} и отклоняется валидацией.
    compare = await client.get("/api/selections/compare?ids=1,2", headers=tourist)
    assert compare.status_code == 422


async def test_openapi_without_diploma_paths(client: httpx.AsyncClient) -> None:
    paths = (await client.get("/api/openapi.json")).json()["paths"]
    assert not [
        p for p in paths if any(x in p for x in ("/methods/", "/ahp", "/versions", "/kb/import", "/osm", "/route"))
    ]


@pytest.mark.parametrize("name", ["saw", "vikor", "ahp", "kb_import", "catalog_map"])
async def test_flags_off(client: httpx.AsyncClient, name: str) -> None:
    assert (await client.get("/api/config")).json()["features"][name] is False
