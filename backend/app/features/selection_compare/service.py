"""Сравнение подборок: значения критериев городов из соответствующих запусков и лучший по каждому."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.errors import validation_failed
from app.features import hooks
from app.models import Criterion, RunResultCriterion, User
from app.services.matrix import EPS, display_value
from app.services.selections import get_user_selection, selection_out


def parse_ids(raw: str) -> list[int]:
    try:
        ids = list(dict.fromkeys(int(part) for part in raw.split(",") if part.strip()))
    except ValueError:
        raise validation_failed({"ids": "Перечислите номера подборок через запятую"}) from None
    if not 2 <= len(ids) <= 3:
        raise validation_failed({"ids": "Выберите от 2 до 3 подборок"})
    return ids


async def compare(session: AsyncSession, user: User, raw_ids: str) -> dict[str, Any]:
    ids = parse_ids(raw_ids)
    selections = [await get_user_selection(session, user, i) for i in ids]  # чужие и несуществующие — 404
    criteria = {c.id: c for c in (await session.scalars(select(Criterion).where(Criterion.level == "city"))).all()}
    values: dict[int, dict[str, RunResultCriterion]] = {}
    for s in selections:
        if s.run_id is None:
            continue
        rows = (
            await session.scalars(
                select(RunResultCriterion).where(
                    RunResultCriterion.run_id == s.run_id, RunResultCriterion.city_id == s.city_id
                )
            )
        ).all()
        values[s.id] = {criteria[r.criterion_id].code: r for r in rows if r.criterion_id in criteria}
    used = sorted(
        {code for per in values.values() for code in per},
        key=lambda code: next(c.sort_order for c in criteria.values() if c.code == code),
    )
    by_code = {c.code: c for c in criteria.values()}
    table = []
    for code in used:
        crit = by_code[code]
        cells: dict[str, Any] = {}
        present: list[tuple[int, float]] = []
        for s in selections:
            rc = values.get(s.id, {}).get(code)
            if rc is None:
                cells[str(s.id)] = None
                continue
            raw = float(rc.raw_value)
            cells[str(s.id)] = {
                "raw": raw,
                "display": display_value(code, raw),
                "normalized": float(rc.normalized_value),
            }
            present.append((s.id, raw))
        best = None
        if len(present) >= 2:
            pick = max if crit.direction == "max" else min
            target = pick(v for _, v in present)
            leaders = [sid for sid, v in present if abs(v - target) < EPS]
            best = str(leaders[0]) if len(leaders) < len(present) else None  # все равны — лучшего нет
        table.append({"code": code, "name": crit.name, "direction": crit.direction, "values": cells, "best": best})
    out = []
    for s in selections:
        data = (await selection_out(session, s)).model_dump(mode="json")
        data.update(await hooks.selection_extras(session, s))
        out.append(data)
    return {"selections": out, "criteria": table}
