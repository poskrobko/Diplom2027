"""Фейковые эндпоинты ИИ-сервиса дипломной редакции (контракт 08) — эталонные упрощённые реализации.

SAW, VIKOR, сводный рейтинг Борда, МАИ (степенной метод), чувствительность (по сетке), маршрут
(жадная вставка), обоснование и корректировка весов. Точность алгоритмов проверяется тестами
ИИ-сервиса; здесь важны формат ответа и детерминированность.
"""

import math
from datetime import date, timedelta

import httpx

from tests.fake_ai import _meta, topsis

RI = {1: 0.0, 2: 0.0, 3: 0.58, 4: 0.90, 5: 1.12, 6: 1.24, 7: 1.32, 8: 1.41, 9: 1.45}
SAATY = sorted({1 / k for k in range(1, 10)} | {float(k) for k in range(1, 10)})
WEEKDAYS = ("Пн", "Вт", "Ср", "Чт", "Пт", "Сб", "Вс")


def _weights(criteria: list[dict]) -> tuple[list[dict], dict[str, float]]:
    crit = [c for c in criteria if c["weight"] > 0]
    total = sum(c["weight"] for c in crit)
    return crit, {c["code"]: c["weight"] / total for c in crit}


def _ranked(items: list[dict]) -> list[dict]:
    items.sort(key=lambda x: (-x["score"], x["id"]))
    for n, item in enumerate(items, start=1):
        item["rank"] = n
    return items


def saw(criteria: list[dict], alternatives: list[dict]) -> dict:
    crit, w = _weights(criteria)
    ranking = []
    cols = {c["code"]: [a["values"][c["code"]] for a in alternatives] for c in crit}
    for a in alternatives:
        r = {}
        for c in crit:
            k, x = c["code"], a["values"][c["code"]]
            if c["direction"] == "max":
                hi = max(cols[k])
                r[k] = x / hi if hi else 0.0
            else:
                lo = min(cols[k])
                r[k] = 1.0 if x == 0 else lo / x
        contributions = {k: w[k] * r[k] for k in r}
        ranking.append(
            {"id": a["id"], "score": sum(contributions.values()), "normalized": r, "contributions": contributions}
        )
    return {"method": "saw", "weights": w, "ranking": _ranked(ranking)}


def vikor(criteria: list[dict], alternatives: list[dict], v: float = 0.5) -> dict:
    crit, w = _weights(criteria)
    best, worst = {}, {}
    for c in crit:
        col = [a["values"][c["code"]] for a in alternatives]
        best[c["code"]], worst[c["code"]] = (max(col), min(col)) if c["direction"] == "max" else (min(col), max(col))
    d, s_val, r_val = {}, {}, {}
    for a in alternatives:
        row = {}
        for c in crit:
            k = c["code"]
            span = best[k] - worst[k]
            row[k] = 0.0 if span == 0 else w[k] * (best[k] - a["values"][k]) / span
        d[a["id"]] = row
        s_val[a["id"]] = sum(row.values())
        r_val[a["id"]] = max(row.values()) if row else 0.0
    s_star, s_minus = min(s_val.values()), max(s_val.values())
    r_star, r_minus = min(r_val.values()), max(r_val.values())
    q = {}
    for i in s_val:
        t1 = 0.0 if s_minus == s_star else (s_val[i] - s_star) / (s_minus - s_star)
        t2 = 0.0 if r_minus == r_star else (r_val[i] - r_star) / (r_minus - r_star)
        q[i] = v * t1 + (1 - v) * t2
    ranking = []
    for a in alternatives:
        i = a["id"]
        score = 1 - q[i]
        denom = sum(w[k] - d[i][k] for k in w)
        contributions = {k: (score * (w[k] - d[i][k]) / denom if denom else score * w[k]) for k in w}
        ranking.append(
            {"id": i, "score": score, "normalized": {k: 1 - d[i][k] for k in w}, "contributions": contributions}
        )
    ranking = _ranked(ranking)
    m = len(ranking)
    dq = 1 / (m - 1) if m > 1 else 0.0
    a1 = ranking[0]["id"]
    c1 = m < 2 or q[ranking[1]["id"]] - q[a1] >= dq
    c2 = s_val[a1] == min(s_val.values()) or r_val[a1] == min(r_val.values())
    if not c1:
        compromise = [r["id"] for r in ranking if q[r["id"]] - q[a1] < dq]
    elif not c2:
        compromise = [a1, ranking[1]["id"]]
    else:
        compromise = [a1]
    return {
        "method": "vikor",
        "weights": w,
        "ranking": ranking,
        "vikor": {"S": s_val, "R": r_val, "Q": q, "dq": dq, "c1": c1, "c2": c2, "compromise_set": compromise},
    }


RANKERS = {"topsis": topsis, "saw": saw, "vikor": vikor}


def _kendall_w(ranks: list[dict[int, int]]) -> float:
    m, ids = len(ranks), list(ranks[0])
    n = len(ids)
    if n < 2 or m < 2:
        return 1.0
    sums = [sum(r[i] for r in ranks) for i in ids]
    mean = sum(sums) / n
    s = sum((x - mean) ** 2 for x in sums)
    return 12 * s / (m**2 * (n**3 - n))


def consensus(fake, body: dict) -> httpx.Response:
    by_method = {m: RANKERS[m](body["criteria"], body["alternatives"]) for m in body["methods"]}
    n = len(body["alternatives"])
    ranks = {m: {r["id"]: r["rank"] for r in resp["ranking"]} for m, resp in by_method.items()}
    rows = []
    for a in body["alternatives"]:
        i = a["id"]
        rows.append({"id": i, "borda": sum(n - ranks[m][i] for m in ranks), "ranks": {m: ranks[m][i] for m in ranks}})
    rows.sort(key=lambda r: (-r["borda"], r["ranks"].get("topsis", 0), r["id"]))
    for k, row in enumerate(rows, start=1):
        row["rank"] = k
    leaders = {resp["ranking"][0]["id"] for resp in by_method.values()}
    return httpx.Response(
        200,
        json={
            "by_method": by_method,
            "consensus": rows,
            "agreement": {"same_leader": len(leaders) == 1, "kendall_w": round(_kendall_w(list(ranks.values())), 4)},
        },
    )


def _matrix(items: list[str], upper: list[list[float]]) -> list[list[float]]:
    n = len(items)
    a = [[1.0] * n for _ in range(n)]
    for i, row in enumerate(upper):
        for k, value in enumerate(row):
            j = i + 1 + k
            a[i][j], a[j][i] = value, 1 / value
    return a


def ahp_weights(fake, body: dict) -> httpx.Response:
    out, local = [], {}
    for m in body["matrices"]:
        items = m["items"]
        a = _matrix(items, m["upper"])
        n = len(items)
        w = [1 / n] * n
        for _ in range(1000):
            nxt = [sum(a[i][j] * w[j] for j in range(n)) for i in range(n)]
            total = sum(nxt)
            nxt = [x / total for x in nxt]
            if max(abs(x - y) for x, y in zip(nxt, w, strict=True)) < 1e-9:
                w = nxt
                break
            w = nxt
        lam = sum(sum(a[i][j] * w[j] for j in range(n)) / w[i] for i in range(n)) / n
        ci = (lam - n) / (n - 1) if n > 2 else 0.0
        cr = ci / RI[n] if n > 2 else 0.0
        suggestion = None
        if cr > 0.10:
            best = max(
                ((i, j) for i in range(n) for j in range(i + 1, n)),
                key=lambda p: abs(math.log(a[p[0]][p[1]]) - math.log(w[p[0]] / w[p[1]])),
            )
            i, j = best
            target = w[i] / w[j]
            suggestion = {
                "row": items[i],
                "col": items[j],
                "current": a[i][j],
                "recommended": min(SAATY, key=lambda s: abs(math.log(s) - math.log(target))),
            }
        weights = {items[i]: w[i] for i in range(n)}
        local[m["code"]] = weights
        out.append(
            {
                "code": m["code"],
                "weights": weights,
                "lambda_max": lam,
                "ci": ci,
                "cr": cr,
                "consistent": cr <= 0.10,
                "suggestion": suggestion,
            }
        )
    groups = body.get("hierarchy", {}).get("groups", {})
    global_weights = {
        c: local.get("groups", {}).get(g, 0.0) * local.get(g, {}).get(c, 0.0)
        for g, crit in groups.items()
        for c in crit
    }
    return httpx.Response(
        200, json={"matrices": out, "global_weights": global_weights, "consistent": all(m["consistent"] for m in out)}
    )


def _leader(method: str, criteria: list[dict], alternatives: list[dict]) -> tuple[int, dict]:
    resp = RANKERS[method](criteria, alternatives)
    return resp["ranking"][0]["id"], {str(r["id"]): r["score"] for r in resp["ranking"]}


def sensitivity(fake, body: dict) -> httpx.Response:
    method = body.get("method", "topsis")
    crit, w = _weights(body["criteria"])
    alts = body["alternatives"]
    leader, scores = _leader(method, crit, alts)
    top3 = sorted(scores, key=lambda k: -scores[k])[:3]
    step = body.get("step", 0.01)
    out, curves = [], {}

    def with_weight(code: str, value: float) -> list[dict]:
        rest = 1 - w[code]
        return [
            {**c, "weight": value if c["code"] == code else (w[c["code"]] * (1 - value) / rest if rest else 0.0)}
            for c in crit
        ]

    for c in crit:
        k = c["code"]
        grid = [round(i * step, 6) for i in range(round(1 / step) + 1)]
        leaders = [_leader(method, [x for x in with_weight(k, g) if x["weight"] > 0] or crit, alts)[0] for g in grid]
        current = w[k]
        idx = min(range(len(grid)), key=lambda i: abs(grid[i] - current))
        lo_i = idx
        while lo_i > 0 and leaders[lo_i - 1] == leader:
            lo_i -= 1
        hi_i = idx
        while hi_i < len(grid) - 1 and leaders[hi_i + 1] == leader:
            hi_i += 1
        low, high = grid[lo_i], grid[hi_i]
        out.append(
            {
                "code": k,
                "weight": round(current, 4),
                "low": low,
                "high": high,
                "leader_below": leaders[lo_i - 1] if lo_i > 0 else None,
                "leader_above": leaders[hi_i + 1] if hi_i < len(grid) - 1 else None,
                "margin": round(min(current - low, high - current), 4),
            }
        )
        curves[k] = [
            {
                "w": g,
                "scores": {
                    i: s
                    for i, s in _leader(method, [x for x in with_weight(k, g) if x["weight"] > 0] or crit, alts)[
                        1
                    ].items()
                    if i in top3
                },
            }
            for g in [round(i * 0.05, 2) for i in range(21)]
        ]
    stability = sum(1 for c in out if c["margin"] >= 0.05) / len(out) if out else 1.0
    return httpx.Response(
        200, json={"method": method, "leader": leader, "criteria": out, "stability": stability, "curves": curves}
    )


def _hhmm(minutes: int) -> str:
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def route(fake, body: dict) -> httpx.Response:
    start_h, start_m = map(int, body["day_start"].split(":"))
    day0 = start_h * 60 + start_m
    first = date.fromisoformat(body["date_from"])
    items = sorted(body["items"], key=lambda i: (-i["score"], i["id"]))
    days = [
        {"day": d + 1, "items": [], "pos": body["start"], "time": day0, "travel": 0, "visit": 0}
        for d in range(body["days"])
    ]
    unscheduled = []

    def dist(a: dict, b: dict) -> float:
        r = 6371.0
        p1, p2 = math.radians(a["lat"]), math.radians(b["lat"])
        dp, dl = p2 - p1, math.radians(b["lon"] - a["lon"])
        h = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
        return 2 * r * math.asin(math.sqrt(h)) * 1.3

    for item in items:
        if (item.get("opening_hours") or "").strip() == "off":
            unscheduled.append({"id": item["id"], "reason": "closed"})
            continue
        placed = False
        for day in sorted(days, key=lambda d: (d["visit"] + d["travel"], d["day"])):
            travel = round(dist(day["pos"], item) / body["speed_kmh"] * 60)
            end = day["time"] + travel + item["duration_min"]
            if len(day["items"]) >= body["max_per_day"] or end > day0 + body["day_minutes"]:
                continue
            arrive = day["time"] + travel
            day["items"].append({"id": item["id"], "arrive": _hhmm(arrive), "depart": _hhmm(end), "travel_min": travel})
            day["time"], day["pos"] = end, item
            day["travel"] += travel
            day["visit"] += item["duration_min"]
            placed = True
            break
        if not placed:
            unscheduled.append({"id": item["id"], "reason": "no_time"})
    out_days = []
    for d in days:
        current = first + timedelta(days=d["day"] - 1)
        out_days.append(
            {
                "day": d["day"],
                "date": current.isoformat(),
                "weekday": WEEKDAYS[current.weekday()],
                "items": d["items"],
                "travel_min": d["travel"],
                "visit_min": d["visit"],
                "free_min": body["day_minutes"] - d["travel"] - d["visit"],
            }
        )
    total = sum(i["score"] for i in body["items"] if i["id"] not in {u["id"] for u in unscheduled})
    return httpx.Response(
        200,
        json={"days": out_days, "unscheduled": unscheduled, "total_score": round(total, 4), "algorithm": "greedy+2opt"},
    )


def explain(fake, body: dict) -> httpx.Response:
    top = body["top"][0]
    strengths = ", ".join(top["strengths"]).lower() or "баланс критериев"
    text = f"Лучше всего вам подходит {top['name']} ({top['country']}): сильные стороны — {strengths}."
    if fake.explain_mode != "llm":
        text = body["template"]
    mode = "llm" if fake.explain_mode == "llm" else "template"
    return httpx.Response(200, json={"text": text, "mode": mode, "meta": _meta("explain", fake.explain_mode)})


def profile_learn(fake, body: dict) -> httpx.Response:
    weights, u = body["weights"], body["utilities"]
    mean = sum(u.values()) / len(u) if u else 0.0
    after, changes = {}, []
    for code, w in weights.items():
        liked, disliked = code in body["liked"], code in body["disliked"]
        if w == 0 and not (liked or disliked):
            after[code] = w
            continue
        delta = (
            2 * ((body["rating"] - 3) / 2) * (u.get(code, mean) - mean)
            + (1.0 if liked else 0.0)
            - (1.0 if disliked else 0.0)
        )
        new = max(0, min(5, round(w + delta)))
        after[code] = new
        if new != w:
            reason = (
                "Вы отметили «понравилось»"
                if liked
                else "Вы отметили «не понравилось»"
                if disliked
                else "Оценка подборки"
            )
            changes.append({"code": code, "from": w, "to": new, "reason": reason})
    return httpx.Response(200, json={"weights_after": after, "changes": changes, "meta": _meta("profile_learn", "llm")})


DIPLOMA_HANDLERS = {
    "/v1/rank/consensus": consensus,
    "/v1/ahp/weights": ahp_weights,
    "/v1/sensitivity": sensitivity,
    "/v1/route": route,
    "/v1/explain": explain,
    "/v1/profile/learn": profile_learn,
}
