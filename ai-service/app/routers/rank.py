from __future__ import annotations

from fastapi import APIRouter, Request

from app.errors import InputValidationError
from app.methods.base import build_problem
from app.methods.registry import available_methods, get_method
from app.schemas import MethodInfo, RankRequest

router = APIRouter(tags=["methods"])


@router.get("/methods", response_model=list[MethodInfo], summary="Методы МПР текущей редакции")
async def methods(request: Request) -> list[MethodInfo]:
    return [
        MethodInfo(code=m.code, name=m.name, description=m.description)
        for m in available_methods(request.app.state.features)
    ]


@router.post("/rank", summary="Многокритериальное ранжирование альтернатив")
async def rank(body: RankRequest, request: Request) -> dict:
    spec = get_method(body.method, request.app.state.features)
    try:
        problem = build_problem(
            ((c.code, c.weight, c.direction) for c in body.criteria),
            ((a.id, a.values) for a in body.alternatives),
        )
    except ValueError as exc:
        raise InputValidationError(str(exc)) from exc
    try:
        return spec.func(problem)
    except ValueError as exc:
        raise InputValidationError(str(exc)) from exc
