"""POST /v1/sensitivity — устойчивость лидера к изменению весов критериев."""

from __future__ import annotations

from fastapi import APIRouter, Request

from app.errors import InputValidationError, MethodUnavailableError
from app.methods.base import build_problem
from app.methods.registry import get_method
from app.methods.sensitivity import SCORERS, sensitivity
from app.schemas import SensitivityRequest

router = APIRouter(tags=["methods"])


def _r(x: float) -> float:
    return round(float(x), 4)


@router.post("/sensitivity", summary="Анализ чувствительности ранжирования к весам")
def run_sensitivity(body: SensitivityRequest, request: Request) -> dict:
    get_method(body.method, request.app.state.features)  # метод должен быть включён в редакции
    scorer = SCORERS.get(body.method)
    if scorer is None:
        raise MethodUnavailableError(body.method)
    try:
        problem = build_problem(
            ((c.code, c.weight, c.direction) for c in body.criteria),
            ((a.id, a.values) for a in body.alternatives),
        )
        res = sensitivity(problem.matrix, problem.weights, problem.directions, problem.ids, scorer, body.step)
    except ValueError as exc:
        raise InputValidationError(str(exc)) from exc
    codes = problem.codes
    return {
        "method": body.method,
        "leader": res.leader,
        "step": body.step,
        "criteria": [
            {
                "code": codes[c.index],
                "weight": _r(c.weight),
                "low": _r(c.low),
                "high": _r(c.high),
                "leader_below": c.leader_below,
                "leader_above": c.leader_above,
                "margin": _r(c.margin),
            }
            for c in res.criteria
        ],
        "stability": _r(res.stability),
        "curves": {
            codes[c.index]: [{"w": _r(w), "scores": {str(i): _r(s) for i, s in sc.items()}} for w, sc in c.curve]
            for c in res.criteria
        },
    }
