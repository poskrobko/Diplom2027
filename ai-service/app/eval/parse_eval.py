"""Точность разбора текста в профиль по полям (LLM и резервный алгоритм)."""

from __future__ import annotations

import json
import statistics
from datetime import date
from pathlib import Path
from typing import Any

from app.config import Settings
from app.container import build_container
from app.services.profile_schema import ProfileDraft

SCALAR_FIELDS = [
    "month", "nights", "adults", "children", "budget_byn", "visa_free_only",
    "max_flight_hours", "preferred_climate", "min_stars",
]
SET_FIELDS = ["categories", "amenities", "weights_high"]
FIELDS = SCALAR_FIELDS + SET_FIELDS


def extract(draft: ProfileDraft) -> dict[str, Any]:
    c = draft.constraints
    return {
        "month": c.month,
        "nights": c.nights,
        "adults": c.adults,
        "children": c.children,
        "budget_byn": c.budget_byn,
        "visa_free_only": c.visa_free_only,
        "max_flight_hours": c.max_flight_hours,
        "preferred_climate": c.preferred_climate,
        "min_stars": draft.hotel.min_stars,
        "categories": sorted(draft.interest_categories),
        "amenities": sorted(draft.hotel.amenities),
        "weights_high": sorted(k for k, w in draft.weights.items() if w >= 4),
    }


def _eq(a: Any, b: Any) -> bool:
    if isinstance(a, int | float) and isinstance(b, int | float) and not isinstance(a, bool | None):
        return abs(float(a) - float(b)) < 0.5
    return a == b


def check_field(field: str, predicted: Any, case: dict) -> bool:
    expected = case["expected"].get(field, [] if field in SET_FIELDS else None)
    if field in SET_FIELDS:
        required = set(expected)
        optional = set(case.get("optional", {}).get(field, []))
        got = set(predicted)
        return required <= got <= required | optional
    accept = [expected, *case.get("accept", {}).get(field, [])]
    return any(_eq(predicted, a) for a in accept)


async def run_parse_eval(settings: Settings, mode: str, cases_path: Path, out_dir: Path) -> dict:
    data = json.loads(cases_path.read_text(encoding="utf-8"))
    today = date.fromisoformat(data.get("today", date.today().isoformat()))
    container = build_container(settings, features={})
    service = container.parse_service
    details = []
    per_field = {f: 0 for f in FIELDS}
    null_slots = hallucinations = 0
    latencies: list[int] = []
    fallbacks = 0
    try:
        for case in data["cases"]:
            outcome = await service.parse(
                case["text"], today, use_llm=(mode != "fallback"), hybrid=(mode == "hybrid")
            )
            if mode != "fallback" and outcome.meta.mode != "llm":
                fallbacks += 1
            latencies.append(outcome.meta.latency_ms)
            pred = extract(outcome.draft)
            wrong = {}
            for f in FIELDS:
                ok = check_field(f, pred[f], case)
                per_field[f] += ok
                if not ok:
                    wrong[f] = {"predicted": pred[f], "expected": case["expected"].get(f)}
                # «Выдумывание»: значение там, где в тексте ничего нет (и альтернатив не допускается).
                if f in SCALAR_FIELDS and f not in case["expected"] and f not in case.get("accept", {}):
                    null_slots += 1
                    hallucinations += pred[f] is not None
            details.append(
                {
                    "id": case["id"],
                    "text": case["text"],
                    "mode": outcome.meta.mode,
                    "latency_ms": outcome.meta.latency_ms,
                    "correct_fields": len(FIELDS) - len(wrong),
                    "errors": wrong,
                    "meta_error": outcome.meta.error,
                }
            )
    finally:
        await container.aclose()

    n = len(data["cases"])
    report = {
        "operation": "parse_profile",
        "mode": mode,
        "date": date.today().isoformat(),
        "provider": container.llm.name,
        "model": container.llm.model if mode != "fallback" else "keyword_parser",
        "prompt_version": service.prompt.version_id if mode != "fallback" else None,
        "cases": n,
        "fields": FIELDS,
        "field_accuracy": {f: round(per_field[f] / n, 3) for f in FIELDS},
        "overall_accuracy": round(sum(per_field.values()) / (n * len(FIELDS)), 3),
        "exact_cases": round(sum(1 for d in details if not d["errors"]) / n, 3),
        "hallucination_rate": round(hallucinations / null_slots, 3) if null_slots else 0.0,
        "latency_ms": {
            "mean": round(statistics.mean(latencies)),
            "median": round(statistics.median(latencies)),
            "p95": sorted(latencies)[max(0, round(0.95 * n) - 1)],
            "max": max(latencies),
        },
        "llm_fallbacks": fallbacks,
        "details": details,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    suffix = "" if cases_path.stem == "parse_profile_cases" else f"_{cases_path.stem}"
    report["cases_file"] = cases_path.name
    path = out_dir / f"parse_{mode}_{report['date']}{suffix}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    report["_path"] = str(path)
    return report


def print_parse_report(report: dict) -> None:
    print(f"Разбор текста в профиль — режим {report['mode']}, модель {report['model']}, случаев {report['cases']}")
    print(f"{'Поле':<20}Точность")
    for f, acc in report["field_accuracy"].items():
        print(f"{f:<20}{acc:.1%}")
    print(f"{'В целом':<20}{report['overall_accuracy']:.1%}")
    print(f"Полностью верных случаев: {report['exact_cases']:.1%}")
    print(f"Доля «выдуманных» значений (не было в тексте): {report['hallucination_rate']:.1%}")
    lat = report["latency_ms"]
    print(f"Задержка, мс: средняя {lat['mean']}, медиана {lat['median']}, p95 {lat['p95']}, макс {lat['max']}")
    if report["mode"] != "fallback":
        print(f"Переходов на резервный алгоритм: {report['llm_fallbacks']}")
    print(f"Отчёт: {report['_path']}")
