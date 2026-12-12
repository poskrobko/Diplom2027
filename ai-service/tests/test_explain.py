"""Обоснование LLM: проверка фактов (города, числа), повтор, резервный шаблон, кэш, выключатель."""

from __future__ import annotations

import json

import pytest

from app.features.explain.facts import facts_text, template_text
from app.features.explain.grounding import check_text, extract_numbers
from app.features.explain.schemas import ExplainRequest
from app.features.explain.service import build_facts
from app.llm.base import ProviderError
from tests.conftest import DIPLOMA_FEATURES, FakeLLM

REQUEST = {
    "method": "topsis",
    "cities": [
        {"id": 12, "name": "Анталья", "country": "Турция", "rank": 1, "score": 0.61,
         "strengths": [{"code": "beach", "name": "Пляжный отдых", "value": 10},
                       {"code": "trip_cost", "name": "Стоимость поездки", "display": "1 450 \ue000"}],
         "weaknesses": [{"code": "culture", "name": "Культура и история", "value": 5}]},
        {"id": 29, "name": "Барселона", "country": "Испания", "rank": 2, "score": 0.57,
         "strengths": [{"code": "culture", "name": "Культура и история", "value": 9}]},
        {"id": 25, "name": "Рим", "country": "Италия", "rank": 3, "score": 0.52,
         "strengths": [{"code": "gastronomy", "name": "Гастрономия", "value": 9}]},
    ],
    "excluded": [{"reason": "Нужна виза", "count": 4, "cities": ["Лондон"]}],
    "profile": {"month": 7, "nights": 7, "adults": 2, "children": 1, "budget_byn": 2000, "visa_free_only": True,
                "important": [{"code": "beach", "name": "Пляжный отдых", "weight": 5},
                              {"code": "trip_cost", "name": "Стоимость поездки", "weight": 5}]},
}

GOOD = (
    "Лучше всего вашему профилю подходит Анталья: здесь отличный пляжный отдых и невысокая стоимость поездки "
    "— около 1 450 руб., а именно это для вас важнее всего. Балл Антальи — 0,61, это первое место рейтинга TOPSIS. "
    "Слабее у этого направления культурная программа. На втором месте Барселона с сильной культурой и историей, "
    "на третьем — Рим с хорошей гастрономией. Направления, для которых нужна виза, например Лондон, исключены."
)
INVENTED_CITY = GOOD.replace("Рим с хорошей гастрономией", "Париж с хорошей гастрономией")
INVENTED_NUMBER = GOOD.replace("Балл Антальи — 0,61", "Температура моря в Анталье — 27 градусов")


def _req() -> ExplainRequest:
    return ExplainRequest.model_validate(REQUEST)


def _facts():
    req = _req()
    return build_facts(req, facts_text(req))


def answer(text: str) -> str:
    return json.dumps({"text": text}, ensure_ascii=False)


# ---------- проверка фактов ----------


def test_good_text_passes() -> None:
    assert check_text(GOOD, _facts()) == []


def test_invented_city_rejected() -> None:
    problems = check_text(INVENTED_CITY, _facts())
    assert any("Париж" in p for p in problems)


def test_invented_city_in_other_case_rejected() -> None:
    text = GOOD + " Похожий отдых можно найти и в Барселоне, и в Стамбуле."
    problems = check_text(text, _facts())
    assert any("Стамбул" in p for p in problems) and not any("Барселон" in p for p in problems)


def test_invented_number_rejected() -> None:
    problems = check_text(INVENTED_NUMBER, _facts())
    assert any("27" in p for p in problems)


def test_numbers_from_input_allowed_in_any_format() -> None:
    facts = _facts()
    for fragment in ("бюджет до 2000 рублей", "бюджет до 2 000 рублей", "балл 0.61", "4 направления", "7 ночей"):
        nums = extract_numbers(fragment)
        assert nums and all(any(abs(x - a) < 1e-9 for a in facts.numbers) for x in nums), fragment
    assert extract_numbers("1 450 руб. и 0,57") == [1450.0, 0.57]


def test_leader_must_be_mentioned_and_sentences_counted() -> None:
    no_leader = "Барселона — хороший вариант. Рим тоже подойдёт. Выбор за вами."
    assert any("лидер" in p for p in check_text(no_leader, _facts()))
    assert any("предложений" in p for p in check_text("Анталья подходит.", _facts()))
    assert check_text("", _facts()) == ["пустой текст"]
    assert any("русском" in p for p in check_text("Antalya is the best choice for you. " * 4, _facts()))


def test_departure_city_and_substrings_allowed() -> None:
    req = _req().model_copy(update={"cities": [_req().cities[0].model_copy(update={"name": "Санкт-Петербург"})]})
    facts = build_facts(req, facts_text(req))
    text = ("Из Минска до Петербурга лететь недолго. Санкт-Петербург подходит вам лучше всего. "
            "Здесь много музеев и интересная архитектура.")
    assert check_text(text, facts) == []


def test_known_cities_from_request_are_forbidden() -> None:
    req = _req().model_copy(update={"known_cities": ["Кутаиси", "Улцинь"]})
    facts = build_facts(req, facts_text(req))
    assert any("Улцинь" in p for p in check_text(GOOD + " Можно съездить и в Улцинь.", facts))


def test_template_passes_own_check() -> None:
    req = _req()
    text = template_text(req)
    assert "Анталья (Турция)" in text and "TOPSIS" in text and "нужна виза — 4" in text
    assert check_text(text, build_facts(req, facts_text(req)), min_sentences=1) == []
    # Минимальный вход: один город без сильных и слабых сторон.
    tiny = ExplainRequest.model_validate({"cities": [{"id": 1, "name": "Батуми", "rank": 1, "score": 0.7}]})
    assert template_text(tiny).startswith("Лучше всего вашему профилю соответствует Батуми.")


def test_facts_text_has_only_input() -> None:
    text = facts_text(_req())
    assert "поездка в июле" in text and "бюджет — до 2000 белорусских рублей" in text
    assert "только страны без визы" in text
    assert "1. Анталья (Турция) — балл 0,61." in text
    assert "Нужна виза — 4 (Лондон)" in text


# ---------- сервис и эндпоинт ----------


def test_llm_good_answer(make_client, auth) -> None:
    llm = FakeLLM([answer(GOOD)])
    c = make_client(llm=llm, features=dict(DIPLOMA_FEATURES))
    body = c.post("/v1/explain", json=REQUEST, headers=auth).json()
    assert body["mode"] == "llm" and body["text"] == " ".join(GOOD.split())
    meta = body["meta"]
    assert meta["operation"] == "explain" and meta["mode"] == "llm" and meta["prompt_version"] == "explain@1"
    assert meta["error"] is None and meta["cached"] is False
    system = llm.calls[0][0]["content"]
    assert "Анталья (Турция) — балл 0,61" in system and "{{facts}}" not in system
    # Повторный запрос — из кэша, модель не вызывается.
    again = c.post("/v1/explain", json=REQUEST, headers=auth).json()
    assert again["meta"]["cached"] is True and again["text"] == body["text"] and len(llm.calls) == 1


def test_invented_city_retry_then_success(make_client, auth) -> None:
    llm = FakeLLM([answer(INVENTED_CITY), answer(GOOD)])
    c = make_client(llm=llm, features=dict(DIPLOMA_FEATURES))
    body = c.post("/v1/explain", json=REQUEST, headers=auth).json()
    assert body["mode"] == "llm" and "Париж" not in body["text"]
    assert "Повторная попытка" in body["meta"]["error"]
    feedback = llm.calls[1][-1]["content"]
    assert "Париж" in feedback and "не прошёл проверку" in feedback


def test_invented_facts_fall_back_to_template(make_client, auth) -> None:
    llm = FakeLLM([answer(INVENTED_CITY), answer(INVENTED_NUMBER)])
    c = make_client(llm=llm, features=dict(DIPLOMA_FEATURES))
    body = c.post("/v1/explain", json=REQUEST, headers=auth).json()
    assert body["mode"] == "template" and body["meta"]["mode"] == "fallback"
    assert body["text"] == template_text(_req())
    assert "проверку фактов" in body["meta"]["error"] and "27" in body["meta"]["error"]
    assert len(llm.calls) == 2
    # Шаблонный ответ не кэшируется: следующий запрос снова идёт в модель.
    llm.responses = [answer(GOOD)]
    assert c.post("/v1/explain", json=REQUEST, headers=auth).json()["mode"] == "llm"


@pytest.mark.parametrize("bad", ["не json", json.dumps({"answer": "x"}), json.dumps(["text"])])
def test_invalid_json_falls_back(make_client, auth, bad) -> None:
    c = make_client(llm=FakeLLM([bad, bad]), features=dict(DIPLOMA_FEATURES))
    body = c.post("/v1/explain", json=REQUEST, headers=auth).json()
    assert body["mode"] == "template"


def test_provider_errors_open_breaker(make_client, auth) -> None:
    llm = FakeLLM([ProviderError("Нет соединения с сервером модели", kind="connect")] * 3)
    c = make_client(llm=llm, features=dict(DIPLOMA_FEATURES))
    for _ in range(3):
        body = c.post("/v1/explain", json=REQUEST, headers=auth).json()
        assert body["mode"] == "template" and "соединения" in body["meta"]["error"]
    body = c.post("/v1/explain", json=REQUEST, headers=auth).json()
    assert body["mode"] == "template" and "отключена" in body["meta"]["error"]
    assert len(llm.calls) == 3  # при открытом выключателе модель не вызывается


def test_explain_validation(diploma_client, auth) -> None:
    r = diploma_client.post("/v1/explain", json={"cities": []}, headers=auth)
    assert r.status_code == 422 and r.json()["code"] == "validation_error"


# ---------- формат запроса сервера ----------

SERVER_REQUEST = {
    "method": "topsis",
    "method_name": "TOPSIS",
    "top": [
        {"id": 12, "name": "Анталья", "country": "Турция", "rank": 1, "score": 0.61,
         "strengths": ["Пляжный отдых", "Стоимость поездки"], "weaknesses": ["Культура и история"]},
        {"id": 29, "name": "Барселона", "country": "Испания", "rank": 2, "score": 0.57,
         "strengths": ["Культура и история"], "weaknesses": []},
    ],
    "excluded": [{"reason": "Нужна виза", "count": 4}],
    "profile": {"month": 7, "nights": 7, "adults": 2, "children": 0, "budget_byn": 2000, "visa_free_only": True,
                "max_flight_hours": None, "preferred_climate": "warm",
                "important_criteria": ["Пляжный отдых", "Стоимость поездки"]},
    "template": "Шаблон сервера: лучше всего подходит Анталья.",
}


def test_server_payload_format_accepted() -> None:
    req = ExplainRequest.model_validate(SERVER_REQUEST)
    assert [c.name for c in req.cities] == ["Анталья", "Барселона"]
    assert req.cities[0].strengths[0].name == "Пляжный отдых"
    assert [i.name for i in req.profile.important] == ["Пляжный отдых", "Стоимость поездки"]
    text = facts_text(req)
    assert "Сильные стороны: Пляжный отдых, Стоимость поездки." in text
    assert "Самое важное для туриста: Пляжный отдых, Стоимость поездки." in text


def test_server_template_used_as_fallback(make_client, auth) -> None:
    c = make_client(llm=FakeLLM([answer(INVENTED_CITY), answer(INVENTED_CITY)]), features=dict(DIPLOMA_FEATURES))
    body = c.post("/v1/explain", json=SERVER_REQUEST, headers=auth).json()
    assert body["mode"] == "template" and body["text"] == SERVER_REQUEST["template"]


def test_false_constraint_claim_rejected() -> None:
    # Город из рейтинга уже прошёл ограничения — «превышает бюджет» о нём ложно.
    text = GOOD.rstrip() + " Её слабая сторона — стоимость поездки, которая немного превышает ваш бюджет."
    assert any("нарушение ограничения" in p for p in check_text(text, _facts()))


def test_sentence_about_excluded_cities_allowed() -> None:
    text = GOOD.rstrip() + " Направления, где стоимость превышает ваш бюджет или нужна виза, исключены."
    assert not any("нарушение ограничения" in p for p in check_text(text, _facts()))
