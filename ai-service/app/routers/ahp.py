"""POST /v1/ahp/weights — веса критериев методом анализа иерархий (МАИ)."""

from __future__ import annotations

from fastapi import APIRouter

from app.errors import InputValidationError
from app.methods.ahp import ROOT_CODE, AhpResult, ahp, global_weights
from app.schemas import AhpRequest

router = APIRouter(tags=["methods"])


def _matrix_out(code: str, items: list[str], res: AhpResult) -> dict:
    sug = res.suggestion
    return {
        "code": code,
        "items": items,
        "weights": {item: round(float(res.weights[k]), 6) for k, item in enumerate(items)},
        "lambda_max": round(res.lambda_max, 4),
        "ci": round(res.ci, 4),
        "cr": round(res.cr, 4),
        "consistent": res.consistent,
        "suggestion": None
        if sug is None
        else {
            "row": items[sug.row],
            "col": items[sug.col],
            "current": round(sug.current, 5),
            "recommended": round(sug.recommended, 5),
        },
    }


@router.post("/ahp/weights", summary="Веса МАИ: собственный вектор, CR, подсказка, глобальные веса")
def ahp_weights(body: AhpRequest) -> dict:
    codes = [m.code for m in body.matrices]
    if len(set(codes)) != len(codes):
        raise InputValidationError("Коды матриц не должны повторяться")
    results: dict[str, AhpResult] = {}
    out = []
    for m in body.matrices:
        try:
            res = ahp(m.upper, len(m.items))
        except ValueError as exc:
            raise InputValidationError(f"Матрица «{m.code}»: {exc}") from exc
        results[m.code] = res
        out.append(_matrix_out(m.code, m.items, res))

    local = {
        m.code: {item: float(results[m.code].weights[k]) for k, item in enumerate(m.items)} for m in body.matrices
    }
    if body.hierarchy is not None and body.hierarchy.groups:
        if ROOT_CODE not in local:
            raise InputValidationError(f"Нет матрицы групп «{ROOT_CODE}»")
        groups = body.hierarchy.groups
        if set(groups) != set(local[ROOT_CODE]):
            raise InputValidationError("Элементы матрицы групп не совпадают с группами иерархии")
        try:
            gw = global_weights(local[ROOT_CODE], local, groups)
        except ValueError as exc:
            raise InputValidationError(str(exc)) from exc
        used = {ROOT_CODE, *groups}
        consistent = all(res.consistent for code, res in results.items() if code in used)
    elif len(body.matrices) == 1:
        gw = local[body.matrices[0].code]
        consistent = results[body.matrices[0].code].consistent
    else:
        raise InputValidationError("Для нескольких матриц нужна иерархия «группы → критерии»")
    return {
        "matrices": out,
        "global_weights": {k: round(v, 6) for k, v in gw.items()},
        "consistent": consistent,
    }
