"""POST /v1/rank/consensus — ранжирование несколькими методами и сводный рейтинг Борда."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.errors import InputValidationError
from app.methods.base import build_problem
from app.methods.consensus import borda, kendall_w
from app.methods.registry import available_methods, get_method
from app.schemas import ConsensusRequest

router = APIRouter(tags=["methods"])


@router.post("/rank/consensus", summary="Сводный рейтинг по нескольким методам (Борда, W Кендалла)")
def rank_consensus(body: ConsensusRequest, request: Request) -> dict:
    features = request.app.state.features
    codes = body.methods or [m.code for m in available_methods(features)]
    if len(set(codes)) != len(codes):
        raise InputValidationError("Методы в запросе не должны повторяться")
    specs = [get_method(code, features) for code in codes]
    try:
        problem = build_problem(
            ((c.code, c.weight, c.direction) for c in body.criteria),
            ((a.id, a.values) for a in body.alternatives),
        )
        by_method = {spec.code: spec.func(problem) for spec in specs}
    except ValueError as exc:
        raise InputValidationError(str(exc)) from exc

    ranks = {code: {row["id"]: row["rank"] for row in res["ranking"]} for code, res in by_method.items()}
    rows = borda(ranks, problem.ids)
    leaders = {res["ranking"][0]["id"] for res in by_method.values()}
    w = kendall_w([[ranks[code][a] for a in problem.ids] for code in ranks])
    return {
        "by_method": by_method,
        "consensus": [{"id": r.id, "rank": r.rank, "borda": r.borda, "ranks": r.ranks} for r in rows],
        "agreement": {"same_leader": len(leaders) == 1, "kendall_w": round(w, 4)},
    }
