// Пояснения к сводному рейтингу простыми словами (контракт 08 §1).
import { formatNumber } from '../../utils/format';

export const METHOD_NAMES: Record<string, string> = { topsis: 'TOPSIS', saw: 'SAW', vikor: 'VIKOR' };
export const METHOD_SUBTITLES: Record<string, string> = {
  topsis: 'близость к идеальному варианту',
  saw: 'взвешенная сумма оценок',
  vikor: 'компромисс между общей пользой и худшим отставанием',
};

export function methodName(code: string, fallback?: string): string {
  return METHOD_NAMES[code] ?? fallback ?? code.toUpperCase();
}

export interface KendallVerdict {
  level: 'high' | 'medium' | 'low';
  color: string;
  title: string;
  text: string;
}

/** Коэффициент конкордации Кендалла (0–1) — словами для неспециалиста. */
export function kendallVerdict(w: number | null | undefined): KendallVerdict {
  const value = typeof w === 'number' && Number.isFinite(w) ? Math.max(0, Math.min(1, w)) : 0;
  const shown = formatNumber(value, 2);
  if (value >= 0.8) {
    return {
      level: 'high',
      color: 'green',
      title: `Высокое согласие методов (W = ${shown})`,
      text: 'Методы почти одинаково расставили города по местам — рекомендации можно доверять.',
    };
  }
  if (value >= 0.5) {
    return {
      level: 'medium',
      color: 'amber',
      title: `Умеренное согласие методов (W = ${shown})`,
      text: 'В целом методы согласны, но некоторые города у них стоят на разных местах. Сравните вкладки методов.',
    };
  }
  return {
    level: 'low',
    color: 'red',
    title: `Слабое согласие методов (W = ${shown})`,
    text: 'Методы заметно расходятся: выбор сильно зависит от способа расчёта. Обратите внимание на сводный рейтинг и анализ чувствительности.',
  };
}

/** Очки Борда за место: m − rank (m — число альтернатив). */
export function bordaPoints(rank: number, total: number): number {
  return Math.max(0, total - rank);
}

/** Разброс мест города по методам: 0 — все методы ставят на одно место. */
export function rankSpread(ranks: Record<string, number>): number {
  const values = Object.values(ranks).filter((v) => Number.isFinite(v));
  if (values.length < 2) return 0;
  return Math.max(...values) - Math.min(...values);
}
