// Разбор ответа GET /api/kb/completeness (контракт 08 §9) и цвет индикатора полноты.
import type { CompletenessCity, CompletenessReport } from '../../api/types';

export interface Row {
  id: number | null;
  name: string;
  country: string | null;
  percent: number;
  issues: { code: string; text: string }[];
}

/** Ответ /kb/completeness: список может называться items или cities, город — объектом или строкой. */
export function completenessRows(report: CompletenessReport | CompletenessCity[] | undefined): Row[] {
  const list = Array.isArray(report) ? report : (report?.items ?? report?.cities ?? []);
  return list.map((c) => {
    const city = c.city;
    const obj = typeof city === 'object' && city !== null ? city : null;
    const country = obj?.country ? (typeof obj.country === 'string' ? obj.country : obj.country.name) : null;
    return {
      id: obj?.id ?? c.city_id ?? null,
      name: obj?.name ?? String(city),
      country,
      percent: Math.max(0, Math.min(100, Math.round(c.percent <= 1 && c.percent > 0 && !Number.isInteger(c.percent) ? c.percent * 100 : c.percent))),
      issues: c.issues ?? [],
    };
  });
}

export function percentColor(p: number): string {
  if (p >= 100) return 'green';
  if (p >= 75) return 'amber';
  return 'red';
}

