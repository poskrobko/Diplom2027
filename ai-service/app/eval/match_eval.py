"""Качество семантического сопоставления: эмбеддинги против резервной близости по словам."""

from __future__ import annotations

import json
import statistics
import time
from datetime import date
from pathlib import Path

from app.config import Settings
from app.container import build_container
from app.fallback.keyword_similarity import keyword_similarities
from app.services.matching import MatchItem


def _metrics(rankings: list[tuple[str, list[str], float]]) -> dict:
    """rankings: (ожидаемый id, ранжированный список id, задержка мс)."""
    n = len(rankings)
    ranks = [order.index(exp) + 1 for exp, order, _ in rankings]
    return {
        "top1_accuracy": round(sum(r == 1 for r in ranks) / n, 3),
        "top3_hit_rate": round(sum(r <= 3 for r in ranks) / n, 3),
        "mrr": round(sum(1 / r for r in ranks) / n, 3),
        "mean_latency_ms": round(statistics.mean(lat for *_, lat in rankings), 1),
    }


async def run_match_eval(settings: Settings, cases_path: Path, out_dir: Path) -> dict:
    data = json.loads(cases_path.read_text(encoding="utf-8"))
    items = data["items"]
    container = build_container(settings, features={})
    matching = container.matching_service
    per_mode: dict[str, list[tuple[str, list[str], float]]] = {"embeddings": [], "fallback": []}
    details = []
    try:
        # Прогрев: векторы описаний считаются один раз (как в системе — заранее, на сервере).
        await container.embedding_service.embed([it["text"] for it in items])
        for q in data["queries"]:
            match_items = [MatchItem(id=it["id"], vector=None, text=it["text"]) for it in items]
            t0 = time.perf_counter()
            res = await matching.similarities(q["query"], match_items, "match_items")
            emb_ms = (time.perf_counter() - t0) * 1000
            if res.mode != "embeddings":
                raise RuntimeError(f"Эмбеддинги недоступны: {res.meta.error}")
            emb_order = [it["id"] for _, it in sorted(zip(res.similarities, items, strict=True),
                                                     key=lambda p: -p[0])]
            t0 = time.perf_counter()
            kw = keyword_similarities(q["query"], [it["text"] for it in items])
            kw_ms = (time.perf_counter() - t0) * 1000
            kw_order = [it["id"] for _, it in sorted(zip(kw, items, strict=True), key=lambda p: -p[0])]
            per_mode["embeddings"].append((q["expected"], emb_order, emb_ms))
            per_mode["fallback"].append((q["expected"], kw_order, kw_ms))
            details.append(
                {
                    "id": q["id"],
                    "query": q["query"],
                    "expected": q["expected"],
                    "embeddings_top3": [
                        {"id": i, "similarity": dict(zip([x["id"] for x in items], res.similarities, strict=True))[i]}
                        for i in emb_order[:3]
                    ],
                    "fallback_top3": [
                        {"id": i, "similarity": dict(zip([x["id"] for x in items], kw, strict=True))[i]}
                        for i in kw_order[:3]
                    ],
                    "embeddings_rank_of_expected": emb_order.index(q["expected"]) + 1,
                    "fallback_rank_of_expected": kw_order.index(q["expected"]) + 1,
                }
            )
    finally:
        await container.aclose()

    report = {
        "operation": "match_items",
        "date": date.today().isoformat(),
        "embedding_model": container.embedder.model,
        "queries": len(data["queries"]),
        "items": len(items),
        "embeddings": _metrics(per_mode["embeddings"]),
        "fallback": _metrics(per_mode["fallback"]),
        "details": details,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"match_{report['date']}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    report["_path"] = str(path)
    return report


def print_match_report(report: dict) -> None:
    print(f"Сопоставление интересов: {report['queries']} запросов × {report['items']} описаний")
    print(f"{'Метрика':<18}{'эмбеддинги':>12}{'fallback':>12}")
    for key, label in [("top1_accuracy", "Top-1"), ("top3_hit_rate", "Top-3"), ("mrr", "MRR"),
                       ("mean_latency_ms", "Задержка, мс")]:
        e, f = report["embeddings"][key], report["fallback"][key]
        print(f"{label:<18}{e:>12}{f:>12}")
    for d in report["details"]:
        print(f"  {d['id']}: ожидалось {d['expected']}; ранг — эмбеддинги {d['embeddings_rank_of_expected']}, "
              f"fallback {d['fallback_rank_of_expected']}")
    print(f"Отчёт: {report['_path']}")
