"""Реестр методов МПР и флаги редакции."""

from __future__ import annotations

from pathlib import Path

import pytest

from app.config import DEFAULT_SHARED_DIR, resolve_features
from app.errors import MethodUnavailableError
from app.methods import registry
from app.methods.base import RankProblem


@pytest.fixture
def dummy_method():
    # Флаг-заглушка (не из features.json): с появлением настоящего SAW флаг «saw» включает и его.
    @registry.register("dummy", name="Dummy", description="Тестовый метод", flag="test_dummy")
    def _rank(problem: RankProblem) -> dict:
        return {"method": "dummy", "ranking": [{"id": i, "rank": n + 1} for n, i in enumerate(problem.ids)]}

    yield
    registry.unregister("dummy")


def test_coursework_has_only_topsis() -> None:
    features = resolve_features("coursework", DEFAULT_SHARED_DIR, overrides={})
    assert not any(features.values())
    registry.load_methods(features)
    assert [m.code for m in registry.available_methods(features)] == ["topsis"]


def test_diploma_edition_flags() -> None:
    features = resolve_features("diploma", DEFAULT_SHARED_DIR, overrides={})
    assert features["saw"] and features["vikor"] and features["ahp"] and features["sensitivity"]


def test_feature_override_env() -> None:
    features = resolve_features("coursework", DEFAULT_SHARED_DIR, overrides={"FEATURE_SAW": "true"})
    assert features["saw"] is True
    features = resolve_features("diploma", DEFAULT_SHARED_DIR, overrides={"FEATURE_VIKOR": "false"})
    assert features["vikor"] is False and features["saw"] is True


def test_load_methods_tolerates_missing_diploma_modules() -> None:
    # Загрузка дипломных модулей по флагам не ломает базовый реестр (модуль может и отсутствовать).
    registry.load_methods({"saw": True, "vikor": True})
    assert "topsis" in [m.code for m in registry.available_methods({})]


def test_disabled_method_raises(dummy_method) -> None:
    with pytest.raises(MethodUnavailableError):
        registry.get_method("dummy", {"test_dummy": False})
    assert registry.get_method("dummy", {"test_dummy": True}).name == "Dummy"
    with pytest.raises(MethodUnavailableError):
        registry.get_method("unknown", {})


def test_rank_disabled_method_400(client, auth, dummy_method) -> None:
    req = {
        "method": "dummy",
        "criteria": [{"code": "a", "weight": 1, "direction": "max"}],
        "alternatives": [{"id": 1, "values": {"a": 1}}],
    }
    r = client.post("/v1/rank", json=req, headers=auth)
    assert r.status_code == 400
    assert r.json()["code"] == "method_unavailable"
    req["method"] = "vikor"
    r = client.post("/v1/rank", json=req, headers=auth)
    assert r.status_code == 400 and r.json()["code"] == "method_unavailable"


def test_enabled_flag_method_available(make_client, auth, dummy_method) -> None:
    c = make_client(features={"test_dummy": True})
    assert [m["code"] for m in c.get("/v1/methods", headers=auth).json()] == ["topsis", "dummy"]
    req = {
        "method": "dummy",
        "criteria": [{"code": "a", "weight": 1, "direction": "max"}],
        "alternatives": [{"id": 1, "values": {"a": 1}}],
    }
    assert c.post("/v1/rank", json=req, headers=auth).json()["method"] == "dummy"


def test_methods_endpoint(client, auth) -> None:
    body = client.get("/v1/methods", headers=auth).json()
    assert body == [
        {"code": "topsis", "name": "TOPSIS", "description": registry.get_method("topsis", {}).description}
    ]


def test_shared_features_file_exists() -> None:
    assert Path(DEFAULT_SHARED_DIR / "features.json").exists()
