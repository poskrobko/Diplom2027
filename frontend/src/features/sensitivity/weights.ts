// Веса для блока «Что если»: исходные значения и сравнение рейтингов.
import type { RunCriterion } from '../../api/types';

/** Исходные оценки 0–5: из профиля запуска, если именно они дали веса подбора; иначе (веса МАИ) —
 *  нормированные веса запуска, приведённые к шкале 0–5. */
export function initialWhatIfWeights(criteria: RunCriterion[], profileWeights?: Record<string, number> | null): Record<string, number> {
  const codes = criteria.map((c) => c.code);
  if (profileWeights && codes.every((c) => typeof profileWeights[c] === 'number')) {
    const fromProfile = normalizeWeights(Object.fromEntries(codes.map((c) => [c, profileWeights[c]])));
    if (criteria.every((c) => Math.abs((fromProfile[c.code] ?? 0) - c.weight) < 0.01)) {
      return Object.fromEntries(codes.map((c) => [c, Math.max(0, Math.min(5, Math.round(profileWeights[c])))]));
    }
  }
  const max = Math.max(0, ...criteria.map((c) => c.weight));
  return Object.fromEntries(criteria.map((c) => [c.code, max > 0 ? Math.max(0, Math.min(5, Math.round((c.weight / max) * 5))) : 0]));
}

/** Нормированные веса 0–1 из оценок 0–5 (как на сервере: w / Σw). */
export function normalizeWeights(weights: Record<string, number>): Record<string, number> {
  const total = Object.values(weights).reduce((s, v) => s + Math.max(0, v), 0);
  return Object.fromEntries(Object.entries(weights).map(([k, v]) => [k, total > 0 ? Math.max(0, v) / total : 0]));
}

/** Изменение места: положительное — город поднялся. */
export function rankDelta(before: number | undefined, after: number): number {
  if (before === undefined) return 0;
  return before - after;
}

export function sameWeights(a: Record<string, number>, b: Record<string, number>): boolean {
  const keys = new Set([...Object.keys(a), ...Object.keys(b)]);
  for (const k of keys) if ((a[k] ?? 0) !== (b[k] ?? 0)) return false;
  return true;
}
