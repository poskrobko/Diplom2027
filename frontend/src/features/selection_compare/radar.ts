// Значения для радара сравнения: «насколько хорошо» относительно лучшей из сравниваемых подборок (0–1).
import type { CompareCriterion } from '../../api/types';
import { criterionInfo } from '../../data/criteria';

/** Линейная нормализация как в SAW: max — x / max x, min — min x / x. Нулевые и пустые значения — 0 (или 1 для min при x = 0). */
export function relativeGoodness(values: Record<string, number | null>, direction: 'min' | 'max'): Record<string, number> {
  const nums = Object.values(values).filter((v): v is number => typeof v === 'number' && Number.isFinite(v));
  const out: Record<string, number> = {};
  for (const [id, v] of Object.entries(values)) {
    if (typeof v !== 'number' || !Number.isFinite(v)) {
      out[id] = 0;
      continue;
    }
    if (direction === 'max') {
      const max = Math.max(...nums);
      out[id] = max > 0 ? Math.max(0, v / max) : 0;
    } else {
      const positive = nums.filter((x) => x > 0);
      if (v <= 0) out[id] = 1;
      else out[id] = positive.length ? Math.min(...positive) / v : 0;
    }
  }
  return out;
}

/** Ряды радара по критериям сравнения: raw-значения, направление — из справочника критериев. */
export function radarSeriesValues(criteria: CompareCriterion[], ids: string[]): Record<string, Record<string, number>> {
  const result: Record<string, Record<string, number>> = Object.fromEntries(ids.map((id) => [id, {}]));
  for (const c of criteria) {
    const direction = criterionInfo(c.code)?.direction ?? 'max';
    const raw = Object.fromEntries(ids.map((id) => [id, c.values[id]?.raw ?? null]));
    const good = relativeGoodness(raw, direction);
    for (const id of ids) result[id][c.code] = good[id] ?? 0;
  }
  return result;
}
