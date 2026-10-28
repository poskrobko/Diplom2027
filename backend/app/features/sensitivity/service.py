"""Анализ чувствительности и «что если» (контракт 08 §3).

При каждом подборе в дипломе сохраняется снимок матрицы (run_matrix): критерии с весами, которые
реально использовались (оценки 0–5 или веса МАИ), и значения альтернатив. По нему ИИ-сервис
считает устойчивость лидера (/v1/sensitivity, результат кэшируется в run_sensitivity), а «что если»
пересчитывает рейтинг (/v1/rank) без записи в БД.
"""

from typing import Any

from pydantic import BaseModel, model_validator
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai_client import AIClient, AIServiceError
from app.errors import AppError, ai_unavailable, not_found, validation_failed
from app.features.common import CriterionMeta, build_city_results, check_method, city_refs, parse_rank_row
from app.models import Criterion, User
from app.models.diploma import RunMatrix, RunSensitivity
from app.services.matrix import EPS, CriterionSpec, RankRow
from app.services.recommendation import get_user_run

STEP = 0.01


class WhatIfInput(BaseModel):
    weights: dict[str, int] | None = None
    weights_normalized: dict[str, float] | None = None
    method: str = "topsis"

    @model_validator(mode="after")
    def _one_of(self) -> "WhatIfInput":
        if (self.weights is None) == (self.weights_normalized is None):
            raise ValueError("Укажите либо weights (оценки 0–5), либо weights_normalized")
        return self


def save_run_matrix(
    session: AsyncSession, run_id: int, specs: list[CriterionSpec], matrix: dict[int, dict[str, float]]
) -> None:
    session.add(
        RunMatrix(
            run_id=run_id,
            matrix={
                "criteria": [
                    {"code": s.code, "name": s.name, "direction": s.direction, "weight": float(s.weight)} for s in specs
                ],
                "alternatives": [{"id": cid, "values": values} for cid, values in matrix.items()],
            },
        )
    )


async def _run_matrix(session: AsyncSession, user: User, run_id: int) -> dict[str, Any]:
    await get_user_run(session, user, run_id)
    stored = await session.get(RunMatrix, run_id)
    if stored is None:
        raise not_found("Для этого запуска нет снимка матрицы (подбор выполнен до включения функции)")
    return stored.matrix


async def _meta(session: AsyncSession, codes: list[str]) -> list[CriterionMeta]:
    rows = (await session.scalars(select(Criterion).where(Criterion.code.in_(codes)))).all()
    return [CriterionMeta(c.code, c.name, c.direction, c.sort_order) for c in rows]


async def sensitivity(session: AsyncSession, ai: AIClient, user: User, run_id: int, method: str) -> dict[str, Any]:
    check_method(method)
    matrix = await _run_matrix(session, user, run_id)
    cached = await session.get(RunSensitivity, (run_id, method))
    if cached is not None:
        result = cached.result
    else:
        if len(matrix["alternatives"]) < 2:
            raise AppError(
                400,
                "not_enough_alternatives",
                "Для анализа чувствительности нужно не менее двух городов-кандидатов",
            )
        payload = {
            "method": method,
            "criteria": [
                {"code": c["code"], "weight": c["weight"], "direction": c["direction"]} for c in matrix["criteria"]
            ],
            "alternatives": matrix["alternatives"],
            "step": STEP,
        }
        try:
            result = await ai.sensitivity(payload, user_id=user.id)
        except AIServiceError as exc:
            raise ai_unavailable(
                "Интеллектуальный сервис недоступен: анализ чувствительности невозможен, повторите попытку позже"
            ) from exc
        result.pop("meta", None)
        session.add(RunSensitivity(run_id=run_id, method=method, result=result))
        await session.commit()
    names = {c["code"]: c["name"] for c in matrix["criteria"]}
    refs = await city_refs(session, {int(a["id"]) for a in matrix["alternatives"]})
    return {
        **result,
        "run_id": run_id,
        "criteria": [{**c, "name": names.get(c.get("code"), c.get("code"))} for c in result.get("criteria", [])],
        "cities": [refs[cid].model_dump() for cid in sorted(refs)],
    }


def _weights(matrix: dict[str, Any], body: WhatIfInput) -> dict[str, float]:
    criteria = {c["code"]: float(c["weight"]) for c in matrix["criteria"]}
    if body.weights is not None:
        given: dict[str, float] = {k: float(v) for k, v in body.weights.items()}
        bad = {f"weights.{k}": "Важность — целое число от 0 до 5" for k, v in body.weights.items() if not 0 <= v <= 5}
        field = "weights"
    else:
        given = dict(body.weights_normalized or {})
        bad = {f"weights_normalized.{k}": "Вес должен быть от 0 до 1" for k, v in given.items() if not 0 <= v <= 1}
        field = "weights_normalized"
        total = sum(criteria.values()) or 1.0
        criteria = {k: v / total for k, v in criteria.items()}
    bad.update({f"{field}.{k}": "Критерий не участвовал в этом подборе" for k in given if k not in criteria})
    if bad:
        raise validation_failed(bad)
    weights = {**criteria, **given}
    if not any(v > EPS for v in weights.values()):
        raise validation_failed({field: "Укажите важность хотя бы одного критерия (больше 0)"})
    return weights


async def what_if(session: AsyncSession, ai: AIClient, user: User, run_id: int, body: WhatIfInput) -> dict[str, Any]:
    """Пересчёт рейтинга по сохранённой матрице с новыми весами; БД (в т. ч. журнал ИИ) не меняется."""
    method = check_method(body.method)
    matrix = await _run_matrix(session, user, run_id)
    weights = _weights(matrix, body)
    active = [c for c in matrix["criteria"] if weights[c["code"]] > EPS]
    codes = [c["code"] for c in active]
    total = sum(weights[c] for c in codes)
    norm = {c: weights[c] / total for c in codes}
    alternatives = [{"id": int(a["id"]), "values": {c: a["values"][c] for c in codes}} for a in matrix["alternatives"]]
    raw = {a["id"]: a["values"] for a in alternatives}
    rows: list[RankRow]
    if len(alternatives) == 1:
        rows = [RankRow(alternatives[0]["id"], 1, 1.0, {c: 1.0 for c in codes}, {c: 0.0 for c in codes})]
    elif not alternatives:
        rows = []
    else:
        criteria = [{"code": c["code"], "weight": weights[c["code"]], "direction": c["direction"]} for c in active]
        try:
            resp = await ai.rank(method, criteria, alternatives, user_id=user.id, journal=False)
            rows = [parse_rank_row(item, codes) for item in resp["ranking"]]
            norm = {k: float(v) for k, v in (resp.get("weights") or norm).items()}
        except AIServiceError as exc:
            raise ai_unavailable(
                "Интеллектуальный сервис недоступен: пересчёт невозможен, повторите попытку позже"
            ) from exc
        except (KeyError, TypeError, ValueError) as exc:
            raise ai_unavailable("Интеллектуальный сервис вернул некорректный результат ранжирования") from exc
    meta = await _meta(session, codes)
    refs = await city_refs(session, {r.id for r in rows})
    by_code = {m.code: m for m in meta}
    return {
        "run_id": run_id,
        "method": method,
        "criteria": [
            {
                "code": c,
                "name": by_code[c].name,
                "direction": by_code[c].direction,
                "weight": round(norm.get(c, 0.0), 4),
            }
            for c in sorted(codes, key=lambda c: by_code[c].sort_order)
        ],
        "results": [r.model_dump(mode="json") for r in build_city_results(rows, raw, norm, meta, refs)],
    }
