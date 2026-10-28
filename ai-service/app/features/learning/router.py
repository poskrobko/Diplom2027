"""POST /v1/profile/learn — предложение новых весов по оценке подборки (флаг `profile_learning`)."""

from __future__ import annotations

from fastapi import APIRouter, Request
from pydantic import BaseModel, ConfigDict, Field

from app.errors import InputValidationError
from app.features.learning.learn import learn_weights

router = APIRouter(tags=["learning"])


class LearnRequest(BaseModel):
    model_config = ConfigDict(extra="ignore")

    weights: dict[str, float] = Field(min_length=1, max_length=50)
    utilities: dict[str, float] = Field(default_factory=dict, max_length=50)
    rating: int = Field(ge=1, le=5)
    liked: list[str] = Field(default_factory=list, max_length=50)
    disliked: list[str] = Field(default_factory=list, max_length=50)
    names: dict[str, str] | None = Field(default=None, max_length=50)


def _num(v: float) -> int | float:
    return int(v) if float(v).is_integer() else v


@router.post("/profile/learn", summary="Предложение корректировки весов по оценке подборки")
async def learn(body: LearnRequest, request: Request) -> dict:
    for code, w in body.weights.items():
        if not 0 <= w <= 5:
            raise InputValidationError(f"Вес критерия «{code}» должен быть от 0 до 5")
    try:
        after, changes = learn_weights(body.weights, body.utilities, body.rating, body.liked, body.disliked)
    except ValueError as exc:
        raise InputValidationError(str(exc)) from exc
    ref = request.app.state.reference
    names = {c.code: c.name for c in (*ref.city_criteria, *ref.hotel_criteria)}
    names.update(body.names or {})
    return {
        "weights_before": {k: _num(v) for k, v in body.weights.items()},
        "weights_after": after,
        "changes": [
            {
                "code": ch.code,
                "name": names.get(ch.code, ch.code),
                "from": _num(ch.before),
                "to": ch.after,
                "delta": round(ch.delta, 4),
                "reason": ch.reason,
            }
            for ch in changes
        ],
    }
