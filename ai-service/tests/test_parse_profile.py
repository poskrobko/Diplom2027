"""Разбор текста: структурированный вывод LLM, постобработка, повтор, fallback, кэш."""

from __future__ import annotations

import json

from app.llm.base import ProviderError
from app.services.profile_schema import LLMRawProfile, build_llm_schema
from tests.conftest import FakeLLM

TEXT = "Хочу в мае на море с ребёнком, до 2000 рублей, без визы"


def llm_answer(**fields) -> str:
    base = {
        "month": None, "nights": None, "adults": None, "children": None, "budget_byn": None,
        "visa_free_only": None, "max_flight_hours": None, "preferred_climate": None,
        "city_weights": {}, "interest_categories": [], "interests_text": None,
        "hotel_weights": {}, "min_stars": None, "amenities": [],
    }
    base.update(fields)
    return json.dumps(base, ensure_ascii=False)


GOOD = llm_answer(
    month=5, children=1, budget_byn=2000, visa_free_only=True, preferred_climate="warm",
    city_weights={"beach": 5, "family_friendly": 5, "trip_cost": 4},
    interest_categories=["beach", "family"], interests_text="море, пляж, отдых с ребёнком",
)


def parse(client, auth, text: str = TEXT, **extra):
    return client.post("/v1/profile/parse", json={"text": text, "today": "2026-10-27", **extra}, headers=auth)


def test_llm_success(make_client, auth) -> None:
    llm = FakeLLM([GOOD])
    r = parse(make_client(llm=llm), auth)
    assert r.status_code == 200, r.text
    body = r.json()
    d = body["draft"]
    assert d["constraints"]["month"] == 5
    assert d["constraints"]["children"] == 1
    assert d["constraints"]["budget_byn"] == 2000
    assert d["constraints"]["visa_free_only"] is True
    assert d["constraints"]["nights"] is None and d["constraints"]["adults"] is None
    assert d["weights"] == {"beach": 5, "family_friendly": 5, "trip_cost": 4}
    assert d["interest_categories"] == ["beach", "family"]
    assert d["hotel"] == {"weights": {}, "min_stars": None, "amenities": []}
    assert "constraints.month" in body["recognized"] and "weights.beach" in body["recognized"]
    assert "constraints.nights" not in body["recognized"]
    meta = body["meta"]
    assert meta["mode"] == "llm" and meta["operation"] == "parse_profile"
    assert meta["prompt_version"] == "parse_profile@1" and meta["cached"] is False and meta["error"] is None
    assert meta["model"] == "fake-llm" and meta["provider"] == "ollama"
    # Промпт содержит допустимые коды и запрет выдумывать значения.
    system = llm.calls[0][0]["content"]
    assert "family_friendly" in system and "beach_access" in system and "museum" in system
    assert "Не придумывай" in system and "2026-10-27" in system


def test_garbage_and_out_of_range_values_are_clamped(make_client, auth) -> None:
    answer = llm_answer(
        month=13, nights=45, adults=0, children="двое", budget_byn=50, visa_free_only="да",
        max_flight_hours=100, preferred_climate="tropical",
        city_weights={"beach": 9, "culture": -2, "unknown_code": 5, "nature": "4", "safety": None},
        interest_categories=["beach", "space_travel", "beach", None],
        interests_text="  море  ",
        hotel_weights={"stars": 3.6, "bogus": 2}, min_stars=7, amenities=["pool", "helipad"],
    )
    body = parse(make_client(llm=FakeLLM([answer]), parse_hybrid=False), auth,
                 text="на море с детьми на 45 ночей, 4 звезды, без визы, бюджет 50 рублей, лететь до 100 часов").json()
    c = body["draft"]["constraints"]
    assert body["meta"]["mode"] == "llm"
    assert c["month"] is None  # 13 — недопустимый месяц, отброшен
    assert c["nights"] == 30 and c["adults"] == 1
    assert c["children"] is None  # «двое» не число — не распознано
    assert c["budget_byn"] == 300 and c["max_flight_hours"] == 24
    assert c["visa_free_only"] is True and c["preferred_climate"] is None
    assert body["draft"]["weights"] == {"beach": 5, "culture": 0, "nature": 4}
    assert body["draft"]["interest_categories"] == ["beach"]
    assert body["draft"]["interests_text"] == "море"
    assert body["draft"]["hotel"] == {"weights": {"stars": 4}, "min_stars": 5, "amenities": ["pool"]}
    notes = " ".join(body["notes"])
    assert "unknown_code" in notes and "helipad" in notes and "вне диапазона" in notes


def test_grounding_drops_invented_values(make_client, auth) -> None:
    answer = llm_answer(month=7, budget_byn=1500, children=2, visa_free_only=True, max_flight_hours=4, min_stars=4)
    body = parse(make_client(llm=FakeLLM([answer]), parse_hybrid=False), auth, text="Хочу летом в горы").json()
    c = body["draft"]["constraints"]
    assert c["month"] == 7
    assert c["budget_byn"] is None and c["children"] is None
    assert c["visa_free_only"] is None and c["max_flight_hours"] is None
    assert body["draft"]["hotel"]["min_stars"] is None
    assert any("не подтверждается текстом" in n for n in body["notes"])


def test_invalid_json_then_retry_success(make_client, auth) -> None:
    llm = FakeLLM(["это не JSON", GOOD])
    body = parse(make_client(llm=llm), auth).json()
    assert body["meta"]["mode"] == "llm"
    assert len(llm.calls) == 2
    retry_msgs = llm.calls[1]
    assert retry_msgs[-2]["role"] == "assistant" and retry_msgs[-1]["role"] == "user"
    assert "невалиден" in retry_msgs[-1]["content"]
    assert body["meta"]["error"].startswith("Повторная попытка")


def test_wrong_shape_twice_goes_fallback(make_client, auth) -> None:
    llm = FakeLLM(['["список", "а не объект"]', '{"city_weights": "строка"}'])
    body = parse(make_client(llm=llm), auth).json()
    assert len(llm.calls) == 2
    assert body["meta"]["mode"] == "fallback"
    assert "не прошёл проверку" in body["meta"]["error"]
    c = body["draft"]["constraints"]
    assert c["month"] == 5 and c["children"] == 1 and c["budget_byn"] == 2000 and c["visa_free_only"] is True


def test_provider_error_goes_fallback(make_client, auth) -> None:
    llm = FakeLLM([ProviderError("Тайм-аут обращения к модели", kind="timeout")])
    body = parse(make_client(llm=llm), auth).json()
    assert body["meta"]["mode"] == "fallback"
    assert body["meta"]["error"] == "Тайм-аут обращения к модели"
    assert body["draft"]["weights"]["beach"] == 5
    assert any("мае" in n for n in body["notes"])


def test_breaker_opens_and_skips_llm(make_client, auth) -> None:
    llm = FakeLLM([ProviderError("сбой", kind="connect")] * 3)
    client = make_client(llm=llm)
    for i in range(3):
        parse(client, auth, text=f"{TEXT} {i}")
    assert len(llm.calls) == 3
    body = parse(client, auth, text=TEXT + " ещё").json()
    assert len(llm.calls) == 3  # выключатель открыт — модель не вызывается
    assert body["meta"]["mode"] == "fallback"
    assert "отключена" in body["meta"]["error"]
    health = client.get("/v1/health").json()
    assert health["llm"]["breaker"] == "open"


def test_cache_hit(make_client, auth) -> None:
    llm = FakeLLM([GOOD])
    client = make_client(llm=llm)
    first = parse(client, auth).json()
    second = parse(client, auth, text="  ХОЧУ в мае на море с ребёнком,   до 2000 рублей, без визы ").json()
    assert len(llm.calls) == 1
    assert second["meta"]["cached"] is True and first["meta"]["cached"] is False
    assert second["draft"] == first["draft"]


def test_fallback_results_not_cached(make_client, auth) -> None:
    llm = FakeLLM([ProviderError("сбой"), GOOD])
    client = make_client(llm=llm)
    assert parse(client, auth).json()["meta"]["mode"] == "fallback"
    assert parse(client, auth).json()["meta"]["mode"] == "llm"


def test_request_reference_lists_used(make_client, auth) -> None:
    llm = FakeLLM([llm_answer(city_weights={"beach": 5, "culture": 5}, interest_categories=["beach", "museum"])])
    body = parse(
        make_client(llm=llm), auth, text="море и музеи",
        criteria=[{"code": "beach", "name": "Пляжный отдых", "level": "city"}],
        categories=[{"code": "beach", "name": "Пляжи"}],
        amenities=[{"code": "pool", "name": "Бассейн"}],
    ).json()
    assert body["draft"]["weights"] == {"beach": 5}
    assert body["draft"]["interest_categories"] == ["beach"]
    assert "culture" not in llm.calls[0][0]["content"].split("Допустимые коды критериев города:")[1].split("\n\n")[0]


def test_text_too_long_422(client, auth) -> None:
    r = parse(client, auth, text="а" * 1001)
    assert r.status_code == 422 and r.json()["code"] == "validation_error"
    r = parse(client, auth, text="   ")
    assert r.status_code == 422


def test_nested_contract_shape_accepted() -> None:
    raw = LLMRawProfile.model_validate(
        {"constraints": {"month": 5}, "weights": {"beach": 5}, "hotel": {"min_stars": 4, "amenities": ["pool"]}}
    )
    assert raw.month == 5 and raw.city_weights == {"beach": 5} and raw.min_stars == 4


def test_llm_schema_structure() -> None:
    schema = build_llm_schema(["beach"], ["stars"], ["museum"], ["pool"])
    assert schema["type"] == "object" and schema["additionalProperties"] is False
    assert set(schema["required"]) >= {"month", "city_weights", "amenities"}
    assert schema["properties"]["interest_categories"]["items"]["enum"] == ["museum"]
    assert schema["properties"]["city_weights"]["properties"]["beach"]["enum"] == [0, 1, 2, 3, 4, 5]


def test_foreign_budget_is_converted_by_rules(make_client, auth) -> None:
    # Умножение на курс не доверяется модели: сумма в $ всегда пересчитывается правилами.
    llm = FakeLLM([llm_answer(month=5, budget_byn=2000)])
    body = parse(make_client(llm=llm), auth, text="В мае на море, до 2000 долларов").json()
    assert body["draft"]["constraints"]["budget_byn"] == 5960


def test_hybrid_supplements_llm_gaps(make_client, auth) -> None:
    # Модель распознала только месяц — бюджет, детей, визу и веса дополняют правила.
    llm = FakeLLM([llm_answer(month=5, city_weights={"beach": 4})])
    body = parse(make_client(llm=llm), auth).json()
    d = body["draft"]
    assert body["meta"]["mode"] == "llm"
    assert d["constraints"]["month"] == 5
    assert d["constraints"]["budget_byn"] == 2000 and d["constraints"]["children"] == 1
    assert d["constraints"]["visa_free_only"] is True
    assert d["weights"]["beach"] == 4  # значение модели не перезаписывается
    assert d["weights"]["family_friendly"] == 5
    assert set(d["interest_categories"]) == {"beach", "family"}
    assert any(n.startswith("Дополнено разбором") for n in body["notes"])


def test_pure_llm_mode_does_not_supplement(make_client, auth) -> None:
    llm = FakeLLM([llm_answer(month=5)])
    body = parse(make_client(llm=llm, parse_hybrid=False), auth).json()
    assert body["draft"]["constraints"]["budget_byn"] is None
    assert body["draft"]["weights"] == {}


def test_interests_match_not_offered_to_llm(make_client, auth) -> None:
    llm = FakeLLM([GOOD])
    parse(make_client(llm=llm), auth)
    assert "interests_match" not in llm.calls[0][0]["content"]
