"""Методы SAW, VIKOR и сводный рейтинг (контракт 08 §1): вызов /v1/rank/consensus и хранение результатов.

Расчёты выполняет ИИ-сервис; сервер сохраняет ранги, баллы и вклады каждого метода
(run_method_results, run_method_criteria), сводный рейтинг Борда (run_consensus) и показатели
согласия (run_agreement). Компромиссное множество VIKOR не хранится — оно однозначно выводится
из баллов VIKOR и условий C1/C2 (производные данные в БД не дублируются).
"""

from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.ai_client import AIClient, AIServiceError
from app.errors import ai_unavailable
from app.features.common import CriterionMeta, build_city_results, check_method, city_refs, parse_rank_row
from app.features.registry import METHODS, method_name
from app.models import Criterion, RecommendationRun, RunResult, RunResultCriterion, User
from app.models.diploma import RunAgreement, RunConsensus, RunMethodCriterion, RunMethodResult
from app.services.matrix import CriterionSpec, RankRow, rank_alternatives
from app.services.recommendation import get_user_run

METHOD_ORDER = [m.code for m in METHODS]


@dataclass
class MethodOutcome:
    code: str
    weights: dict[str, float]
    rows: list[RankRow]
    vikor: dict[str, Any] | None = None


@dataclass
class ConsensusOutcome:
    methods: dict[str, MethodOutcome] = field(default_factory=dict)
    consensus: list[dict[str, int]] = field(default_factory=list)  # {id, rank, borda}
    agreement: dict[str, Any] | None = None  # {same_leader, kendall_w}


def _trivial(methods: list[str], weights: dict[str, float], rows: list[RankRow]) -> ConsensusOutcome:
    """0 или 1 кандидат: методы не вызываются, у всех методов один и тот же результат."""
    outcome = ConsensusOutcome(
        methods={
            m: MethodOutcome(
                m,
                weights,
                rows,
                {"c1": True, "c2": True, "compromise_set": [r.id for r in rows]} if m == "vikor" else None,
            )
            for m in methods
        }
    )
    if rows:
        outcome.consensus = [{"id": rows[0].id, "rank": 1, "borda": 0}]
        outcome.agreement = {"same_leader": True, "kendall_w": 1.0}
    return outcome


async def rank_with_consensus(
    ai: AIClient,
    methods: list[str],
    specs: list[CriterionSpec],
    matrix: dict[int, dict[str, float]],
    user_id: int | None,
) -> tuple[dict[str, float], list[RankRow], ConsensusOutcome]:
    ids = list(matrix)
    if len(ids) < 2:
        weights, rows = await rank_alternatives(ai, "topsis", specs, matrix, user_id)
        return weights, rows, _trivial(methods, weights, rows)

    codes = [s.code for s in specs]
    criteria = [{"code": s.code, "weight": s.weight, "direction": s.direction} for s in specs]
    alternatives = [{"id": i, "values": matrix[i]} for i in ids]
    try:
        resp = await ai.rank_consensus(methods, criteria, alternatives, user_id=user_id)
    except AIServiceError as exc:
        raise ai_unavailable(
            "Интеллектуальный сервис недоступен: ранжирование невозможно, повторите попытку позже"
        ) from exc
    try:
        outcome = ConsensusOutcome()
        for code in methods:
            data = resp["by_method"][code]
            rows = sorted((parse_rank_row(item, codes) for item in data["ranking"]), key=lambda r: r.rank)
            if {r.id for r in rows} != set(ids):
                raise ValueError(code)
            weights = {k: float(v) for k, v in (data.get("weights") or {}).items()}
            outcome.methods[code] = MethodOutcome(code, weights, rows, data.get("vikor") if code == "vikor" else None)
        outcome.consensus = [
            {"id": int(c["id"]), "rank": int(c["rank"]), "borda": round(float(c["borda"]))} for c in resp["consensus"]
        ]
        agreement = resp.get("agreement") or {}
        outcome.agreement = {
            "same_leader": bool(agreement.get("same_leader")),
            "kendall_w": min(1.0, max(0.0, float(agreement.get("kendall_w", 0.0)))),
        }
    except (KeyError, TypeError, ValueError) as exc:
        raise ai_unavailable("Интеллектуальный сервис вернул некорректный результат ранжирования") from exc
    topsis = outcome.methods["topsis"]
    weights = topsis.weights or {s.code: 0.0 for s in specs}
    return weights, topsis.rows, outcome


async def save_method_results(
    session: AsyncSession,
    run_id: int,
    outcome: ConsensusOutcome,
    specs: list[CriterionSpec],
    criterion_ids: dict[str, int],
) -> None:
    for code, method in outcome.methods.items():
        for row in method.rows:
            session.add(
                RunMethodResult(run_id=run_id, method=code, city_id=row.id, rank=row.rank, score=round(row.score, 4))
            )
    await session.flush()  # строки критериев ссылаются на run_method_results
    for code, method in outcome.methods.items():
        for row in method.rows:
            for s in specs:
                session.add(
                    RunMethodCriterion(
                        run_id=run_id,
                        method=code,
                        city_id=row.id,
                        criterion_id=criterion_ids[s.code],
                        normalized_value=round(row.normalized.get(s.code, 0.0), 6),
                        contribution=round(row.contributions.get(s.code, 0.0), 6),
                    )
                )
    for item in outcome.consensus:
        session.add(RunConsensus(run_id=run_id, city_id=item["id"], rank=item["rank"], borda=item["borda"]))
    if outcome.agreement is not None:
        vikor = (outcome.methods.get("vikor") or MethodOutcome("vikor", {}, [])).vikor or {}
        session.add(
            RunAgreement(
                run_id=run_id,
                same_leader=outcome.agreement["same_leader"],
                kendall_w=round(outcome.agreement["kendall_w"], 4),
                vikor_c1=vikor.get("c1") if "vikor" in outcome.methods else None,
                vikor_c2=vikor.get("c2") if "vikor" in outcome.methods else None,
            )
        )


def compromise_set(ranked: list[tuple[int, float]], c1: bool | None, c2: bool | None) -> list[int]:
    """Компромиссное множество VIKOR по баллам (score = 1 − Q) и условиям C1/C2 (контракт 08 §1)."""
    if not ranked:
        return []
    if len(ranked) == 1:
        return [ranked[0][0]]
    q = [(cid, 1.0 - score) for cid, score in ranked]
    dq = 1.0 / (len(ranked) - 1)
    if c1 is False:
        return [cid for cid, value in q if value - q[0][1] < dq - 1e-9]
    if c2 is False:
        return [q[0][0], q[1][0]]
    return [q[0][0]]


async def _stored_results(session: AsyncSession, run_id: int) -> dict[str, list[RunMethodResult]]:
    rows = (
        await session.scalars(
            select(RunMethodResult).where(RunMethodResult.run_id == run_id).order_by(RunMethodResult.rank)
        )
    ).all()
    by_method: dict[str, list[RunMethodResult]] = {}
    for r in rows:
        by_method.setdefault(r.method, []).append(r)
    return by_method


async def run_methods_view(session: AsyncSession, run_id: int) -> dict[str, Any]:
    """Поля methods, consensus, agreement ответа подбора."""
    by_method = await _stored_results(session, run_id)
    agreement = await session.get(RunAgreement, run_id)
    methods = []
    for code in sorted(by_method, key=METHOD_ORDER.index):
        item: dict[str, Any] = {
            "code": code,
            "name": method_name(code),
            "results": [{"city_id": r.city_id, "rank": r.rank, "score": float(r.score)} for r in by_method[code]],
        }
        if code == "vikor":
            c1 = agreement.vikor_c1 if agreement else None
            c2 = agreement.vikor_c2 if agreement else None
            item["vikor"] = {
                "c1": c1,
                "c2": c2,
                "compromise_set": compromise_set([(r.city_id, float(r.score)) for r in by_method[code]], c1, c2),
            }
        methods.append(item)
    ranks: dict[int, dict[str, int]] = {}
    for code, rows in by_method.items():
        for r in rows:
            ranks.setdefault(r.city_id, {})[code] = r.rank
    consensus_rows = (
        await session.scalars(select(RunConsensus).where(RunConsensus.run_id == run_id).order_by(RunConsensus.rank))
    ).all()
    return {
        "methods": methods,
        "consensus": [
            {
                "city_id": c.city_id,
                "rank": c.rank,
                "borda": c.borda,
                "ranks": {m: ranks.get(c.city_id, {}).get(m) for m in sorted(by_method, key=METHOD_ORDER.index)},
            }
            for c in consensus_rows
        ],
        "agreement": None
        if agreement is None
        else {"same_leader": agreement.same_leader, "kendall_w": float(agreement.kendall_w)},
    }


async def method_details(session: AsyncSession, user: User, run_id: int, code: str) -> dict[str, Any]:
    """Полный ответ выбранного метода в формате results (значения и вклады)."""
    check_method(code)
    run: RecommendationRun = await get_user_run(session, user, run_id)
    criteria_by_id = {c.id: c for c in (await session.scalars(select(Criterion))).all()}
    raw: dict[int, dict[str, float]] = {}
    weights: dict[str, float] = {}
    used: dict[str, Criterion] = {}
    for result in run.results:
        for rc in result.criteria:
            crit = criteria_by_id[rc.criterion_id]
            raw.setdefault(result.city_id, {})[crit.code] = float(rc.raw_value)
            weights[crit.code] = float(rc.weight)
            used[crit.code] = crit
    codes = list(used)
    stored = (await _stored_results(session, run_id)).get(code, [])
    rows: list[RankRow]
    if stored:
        crit_rows = (
            await session.scalars(
                select(RunMethodCriterion).where(RunMethodCriterion.run_id == run_id, RunMethodCriterion.method == code)
            )
        ).all()
        norm: dict[int, dict[str, float]] = {}
        contrib: dict[int, dict[str, float]] = {}
        for cr in crit_rows:
            c = criteria_by_id[cr.criterion_id].code
            norm.setdefault(cr.city_id, {})[c] = float(cr.normalized_value)
            contrib.setdefault(cr.city_id, {})[c] = float(cr.contribution)
        rows = [
            RankRow(r.city_id, r.rank, float(r.score), norm.get(r.city_id, {}), contrib.get(r.city_id, {}))
            for r in stored
        ]
    elif code == "topsis":  # запуск без сохранённых результатов методов — основной рейтинг
        rows = [_row_from_result(r, criteria_by_id) for r in run.results]
    else:
        rows = []
    meta = [CriterionMeta(c.code, c.name, c.direction, c.sort_order) for c in used.values()]
    refs = await city_refs(session, {r.id for r in rows})
    view = await run_methods_view(session, run_id)
    vikor = next((m.get("vikor") for m in view["methods"] if m["code"] == code), None)
    return {
        "run_id": run_id,
        "code": code,
        "name": method_name(code),
        "criteria": [
            {"code": c.code, "name": c.name, "direction": c.direction, "weight": round(weights[c.code], 4)}
            for c in sorted(meta, key=lambda c: c.sort_order)
        ],
        "results": [r.model_dump(mode="json") for r in build_city_results(rows, raw, weights, meta, refs)]
        if codes
        else [],
        "vikor": vikor,
    }


def _row_from_result(result: RunResult, criteria_by_id: dict[int, Criterion]) -> RankRow:
    items: list[RunResultCriterion] = list(result.criteria)
    return RankRow(
        result.city_id,
        result.rank,
        float(result.score),
        {criteria_by_id[rc.criterion_id].code: float(rc.normalized_value) for rc in items},
        {criteria_by_id[rc.criterion_id].code: float(rc.contribution) for rc in items},
    )
