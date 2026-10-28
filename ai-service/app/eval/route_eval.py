"""Быстродействие и качество построения маршрута: 7 дней × 20 объектов и реальные данные seed/."""

from __future__ import annotations

import json
import random
import statistics
import time
from collections import Counter
from datetime import date
from pathlib import Path

from app.eval.demo_data import load_seed
from app.features.route.planner import RouteItem, plan_route

DATE_FROM = date(2027, 7, 5)  # понедельник
DAY_START = 9 * 60 + 30
DAY_MINUTES = 480


def _stats(samples: list[float]) -> dict:
    ordered = sorted(samples)
    return {
        "mean_ms": round(statistics.mean(samples), 3),
        "median_ms": round(statistics.median(samples), 3),
        "p95_ms": round(ordered[min(len(ordered) - 1, int(0.95 * len(ordered)))], 3),
        "max_ms": round(max(samples), 3),
    }


def _plan_metrics(plan, items_count: int) -> dict:
    scheduled = sum(len(d.visits) for d in plan.days)
    before = plan.travel_before_2opt
    return {
        "scheduled": scheduled,
        "scheduled_share": round(scheduled / items_count, 4) if items_count else 1.0,
        "unscheduled": dict(Counter(r for _, r in plan.unscheduled)),
        "travel_min": plan.total_travel,
        "travel_before_2opt": before,
        "two_opt_gain_min": before - plan.total_travel,
        "wait_min": sum(v.start - v.arrival for d in plan.days for v in d.visits),
        "total_score": round(plan.total_score, 4),
    }


def _synthetic(instances: int, days: int, n_items: int, hours_pool: list[str | None]) -> dict:
    """Случайные объекты в радиусе ~3 км от центра Барселоны с часами работы из seed/."""
    rnd = random.Random(2027)
    center = (41.3870, 2.1700)
    times, metrics = [], []
    for _ in range(instances):
        items = [
            RouteItem(
                i,
                center[0] + rnd.uniform(-0.027, 0.027),
                center[1] + rnd.uniform(-0.036, 0.036),
                rnd.choice([45, 60, 90, 120, 150]),
                round(rnd.random(), 3),
                rnd.choice(hours_pool),
            )
            for i in range(1, n_items + 1)
        ]
        t0 = time.perf_counter()
        plan = plan_route(center, items, days, DAY_START, DAY_MINUTES, DATE_FROM, 12.0, 5)
        times.append((time.perf_counter() - t0) * 1000)
        metrics.append(_plan_metrics(plan, n_items))
    reasons: Counter[str] = Counter()
    for m in metrics:
        reasons.update(m["unscheduled"])
    return {
        "instances": instances,
        "days": days,
        "items": n_items,
        "time": _stats(times),
        "mean_scheduled_share": round(statistics.mean(m["scheduled_share"] for m in metrics), 4),
        "mean_travel_min": round(statistics.mean(m["travel_min"] for m in metrics), 1),
        "mean_two_opt_gain_min": round(statistics.mean(m["two_opt_gain_min"] for m in metrics), 2),
        "instances_improved_by_2opt": sum(m["two_opt_gain_min"] > 0 for m in metrics),
        "unscheduled_reasons": dict(reasons),
    }


def _real_cities(days: int) -> dict:
    seed = load_seed()
    by_city: dict[str, list[dict]] = {}
    for a in seed["attractions"]:
        by_city.setdefault(a["city_key"], []).append(a)
    times, rows = [], []
    for city in seed["cities"]:
        attrs = sorted(by_city.get(city["key"], []), key=lambda a: (-a["popularity"], a["name"]))
        items = [
            RouteItem(n, a["latitude"], a["longitude"], int(a["visit_duration_min"]), a["popularity"] / 10,
                      a["opening_hours"])
            for n, a in enumerate(attrs, start=1)
        ]
        t0 = time.perf_counter()
        plan = plan_route((city["latitude"], city["longitude"]), items, days, DAY_START, DAY_MINUTES, DATE_FROM)
        times.append((time.perf_counter() - t0) * 1000)
        rows.append({"city": city["name"], "items": len(items), **_plan_metrics(plan, len(items))})
    return {
        "days": days,
        "cities": len(rows),
        "time": _stats(times),
        "mean_scheduled_share": round(statistics.mean(r["scheduled_share"] for r in rows), 4),
        "mean_travel_min": round(statistics.mean(r["travel_min"] for r in rows), 1),
        "per_city": rows,
    }


def run_route_eval(out_dir: Path, instances: int = 100) -> dict:
    seed = load_seed()
    hours_pool = [a["opening_hours"] for a in seed["attractions"]]  # включая None (≈ половина)
    report = {
        "date": date.today().isoformat(),
        "algorithm": "greedy+2opt",
        "params": {"day_start": "09:30", "day_minutes": DAY_MINUTES, "speed_kmh": 12, "max_per_day": 5,
                   "date_from": DATE_FROM.isoformat()},
        "synthetic_7x20": _synthetic(instances, 7, 20, hours_pool),
        "synthetic_14x60": _synthetic(max(10, instances // 5), 14, 60, hours_pool),
        "seed_cities_3_days": _real_cities(3),
        "seed_cities_7_days": _real_cities(7),
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"route_{report['date']}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    report["path"] = str(path)
    return report


def print_route_report(r: dict) -> None:
    print("Построение маршрута (жадная вставка + 2-opt)")
    for key, title in (("synthetic_7x20", "7 дней × 20 объектов"), ("synthetic_14x60", "14 дней × 60 объектов")):
        s = r[key]
        t = s["time"]
        print(f"\n▶ {title}, {s['instances']} случайных задач")
        print(f"  Время, мс: среднее {t['mean_ms']}, медиана {t['median_ms']}, 95% {t['p95_ms']}, макс. {t['max_ms']}")
        print(f"  Размещено объектов: {s['mean_scheduled_share']:.1%}; переходы в среднем {s['mean_travel_min']} мин")
        print(f"  2-opt улучшил {s['instances_improved_by_2opt']} задач, в среднем на {s['mean_two_opt_gain_min']} мин")
        print(f"  Не размещены: {s['unscheduled_reasons'] or 'нет'}")
    for key in ("seed_cities_3_days", "seed_cities_7_days"):
        s = r[key]
        print(f"\n▶ Реальные данные seed/: {s['cities']} городов по 12 объектов, {s['days']} дн.")
        print(f"  Время, мс: медиана {s['time']['median_ms']}, макс. {s['time']['max_ms']}; "
              f"размещено {s['mean_scheduled_share']:.1%}, переходы в среднем {s['mean_travel_min']} мин")
    print(f"\nОтчёт: {r['path']}")
