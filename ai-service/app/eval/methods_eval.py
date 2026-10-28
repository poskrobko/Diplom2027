"""Согласованность и быстродействие методов МПР (TOPSIS, SAW, VIKOR) на демо-матрице seed/."""

from __future__ import annotations

import json
import statistics
import time
from collections.abc import Callable
from datetime import date
from pathlib import Path

import numpy as np

from app.eval.demo_data import SCENARIOS, build_matrix
from app.methods.base import build_problem
from app.methods.consensus import borda, kendall_w
from app.methods.registry import get_method, load_methods
from app.methods.saw import saw
from app.methods.sensitivity import SCORERS, sensitivity
from app.methods.topsis import topsis
from app.methods.vikor import vikor

METHODS = ("topsis", "saw", "vikor")
FEATURES = {"saw": True, "vikor": True}
PURE: dict[str, Callable] = {"topsis": topsis, "saw": saw, "vikor": vikor}


def spearman(a: list[int], b: list[int]) -> float:
    n = len(a)
    if n < 2:
        return 1.0
    d2 = sum((x - y) ** 2 for x, y in zip(a, b, strict=True))
    return 1 - 6 * d2 / (n * (n * n - 1))


def kendall_tau(a: list[int], b: list[int]) -> float:
    n = len(a)
    concordant = discordant = 0
    for i in range(n):
        for j in range(i + 1, n):
            s = (a[i] - a[j]) * (b[i] - b[j])
            concordant += s > 0
            discordant += s < 0
    pairs = n * (n - 1) / 2
    return (concordant - discordant) / pairs if pairs else 1.0


def _timeit(fn: Callable[[], object], repeats: int) -> dict:
    fn()  # прогрев
    samples = []
    for _ in range(repeats):
        t0 = time.perf_counter()
        fn()
        samples.append((time.perf_counter() - t0) * 1000)
    return {
        "mean_ms": round(statistics.mean(samples), 4),
        "median_ms": round(statistics.median(samples), 4),
        "max_ms": round(max(samples), 4),
        "repeats": repeats,
    }


def _scenario_report(sc, repeats: int) -> dict:
    criteria, alternatives = build_matrix(sc)
    names = {a["id"]: a["name"] for a in alternatives}
    problem = build_problem(
        ((c["code"], c["weight"], c["direction"]) for c in criteria),
        ((a["id"], a["values"]) for a in alternatives),
    )
    results = {m: get_method(m, FEATURES).func(problem) for m in METHODS}
    ranks = {m: {row["id"]: row["rank"] for row in res["ranking"]} for m, res in results.items()}
    ids = problem.ids
    rank_lists = {m: [ranks[m][i] for i in ids] for m in METHODS}
    pairs = {}
    for i, a in enumerate(METHODS):
        for b in METHODS[i + 1 :]:
            top5_a = {x for x, r in ranks[a].items() if r <= 5}
            top5_b = {x for x, r in ranks[b].items() if r <= 5}
            pairs[f"{a}-{b}"] = {
                "spearman_rho": round(spearman(rank_lists[a], rank_lists[b]), 4),
                "kendall_tau": round(kendall_tau(rank_lists[a], rank_lists[b]), 4),
                "top5_overlap": len(top5_a & top5_b),
                "same_leader": results[a]["ranking"][0]["id"] == results[b]["ranking"][0]["id"],
            }
    consensus = borda(ranks, ids)
    w = kendall_w([rank_lists[m] for m in METHODS])
    vk = results["vikor"]["vikor"]

    timings = {
        m: _timeit(
            lambda m=m: PURE[m](problem.matrix, problem.weights, problem.directions, problem.ids), repeats
        )
        for m in METHODS
    }
    timings["consensus_all"] = _timeit(
        lambda: [get_method(m, FEATURES).func(problem) for m in METHODS], max(10, repeats // 10)
    )
    t0 = time.perf_counter()
    sens = sensitivity(problem.matrix, problem.weights, problem.directions, ids, SCORERS["topsis"])
    sens_ms = (time.perf_counter() - t0) * 1000

    return {
        "scenario": sc.code,
        "title": sc.title,
        "alternatives": len(ids),
        "criteria": problem.codes,
        "weights": dict(zip(problem.codes, [round(x, 4) for x in np.asarray(problem.weights) / sum(problem.weights)],
                            strict=True)),
        "leaders": {m: names[results[m]["ranking"][0]["id"]] for m in METHODS},
        "top5": {m: [names[r["id"]] for r in results[m]["ranking"][:5]] for m in METHODS},
        "consensus_top5": [names[r.id] for r in consensus[:5]],
        "kendall_w": round(w, 4),
        "pairs": pairs,
        "vikor": {"c1": vk["c1"], "c2": vk["c2"], "dq": vk["dq"],
                  "compromise_set": [names[i] for i in vk["compromise_set"]]},
        "sensitivity_topsis": {
            "leader": names[sens.leader],
            "stability": round(sens.stability, 4),
            "least_stable": sorted(
                ({"code": problem.codes[c.index], "margin": round(c.margin, 4)} for c in sens.criteria),
                key=lambda x: x["margin"],
            )[:3],
            "time_ms": round(sens_ms, 2),
        },
        "timings": timings,
        "ranks": {names[i]: {m: ranks[m][i] for m in METHODS} for i in ids},
    }


def _scaling(repeats: int) -> list[dict]:
    """Время чистых функций методов на синтетических матрицах m × 11."""
    rng = np.random.default_rng(2027)
    dirs = ["min"] + ["max"] * 9 + ["min"]
    weights = rng.integers(1, 6, size=11).astype(float)
    out = []
    for m in (33, 100, 500, 1000, 2000):
        x = rng.uniform(0, 10, size=(m, 11))
        x[:, 0] = rng.uniform(500, 5000, size=m)
        ids = list(range(m))
        row: dict = {"alternatives": m}
        for meth in METHODS:
            fn = PURE[meth]
            row[meth] = _timeit(lambda fn=fn, x=x, ids=ids: fn(x, weights, dirs, ids), max(5, repeats // 10))[
                "median_ms"
            ]
        out.append(row)
    return out


def run_methods_eval(out_dir: Path, repeats: int = 200) -> dict:
    load_methods(FEATURES)
    scenarios = [_scenario_report(sc, repeats) for sc in SCENARIOS]
    report = {
        "date": date.today().isoformat(),
        "data": "seed/ — 33 города; значения критериев рассчитаны упрощённо (app/eval/demo_data.py)",
        "summary": {
            "mean_kendall_w": round(statistics.mean(s["kendall_w"] for s in scenarios), 4),
            "mean_spearman": {
                pair: round(statistics.mean(s["pairs"][pair]["spearman_rho"] for s in scenarios), 4)
                for pair in scenarios[0]["pairs"]
            },
            "same_leader_all_methods": sum(len(set(s["leaders"].values())) == 1 for s in scenarios),
            "scenarios": len(scenarios),
            "median_ms_33x11": {m: round(statistics.mean(s["timings"][m]["median_ms"] for s in scenarios), 4)
                                for m in METHODS},
        },
        "scenarios": scenarios,
        "scaling_median_ms": _scaling(repeats),
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"methods_{report['date']}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    report["path"] = str(path)
    return report


def print_methods_report(r: dict) -> None:
    print(f"Сравнение методов МПР — {r['data']}")
    for s in r["scenarios"]:
        print(f"\n▶ {s['title']} ({s['alternatives']} альтернатив, {len(s['criteria'])} критериев)")
        print("  Лидеры: " + ", ".join(f"{m.upper()} — {n}" for m, n in s["leaders"].items()))
        print("  Сводный топ-5 (Борда): " + ", ".join(s["consensus_top5"]))
        print(f"  W Кендалла: {s['kendall_w']}")
        for pair, p in s["pairs"].items():
            print(f"  {pair}: ρ Спирмена {p['spearman_rho']}, τ Кендалла {p['kendall_tau']}, "
                  f"общих в топ-5 {p['top5_overlap']}/5")
        v = s["vikor"]
        print(f"  VIKOR: C1 {v['c1']}, C2 {v['c2']}, компромисс: {', '.join(v['compromise_set'])}")
        st = s["sensitivity_topsis"]
        print(f"  Чувствительность TOPSIS: устойчивость {st['stability']}, {st['time_ms']} мс")
        print("  Время, мс (медиана): " + ", ".join(f"{m} {s['timings'][m]['median_ms']}" for m in METHODS))
    print("\nМасштабирование (медиана, мс, 11 критериев):")
    for row in r["scaling_median_ms"]:
        print(f"  m = {row['alternatives']}: " + ", ".join(f"{m} {row[m]}" for m in METHODS))
    print(f"\nОтчёт: {r['path']}")
