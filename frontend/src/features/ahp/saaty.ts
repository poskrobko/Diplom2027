// Шкала Саати и вспомогательные расчёты для интерфейса МАИ (контракт 08 §2).
// Сами веса и CR считает ИИ-сервис; здесь — только подписи, преобразования и раскладка матриц.
import { CRITERIA, criterionName } from '../../data/criteria';

/** Значения шкалы слева направо: «левый абсолютно важнее» (9) … «равны» (1) … «правый абсолютно важнее» (1/9). */
export const SAATY_SCALE: readonly number[] = [9, 8, 7, 6, 5, 4, 3, 2, 1, 1 / 2, 1 / 3, 1 / 4, 1 / 5, 1 / 6, 1 / 7, 1 / 8, 1 / 9];

/** Основные градации (у промежуточных 4, 6, 8 подписи нет — они «между»). */
const INTENSITY: Record<number, string> = {
  1: 'одинаково',
  2: 'немного',
  3: 'умеренно',
  4: 'умеренно или значительно',
  5: 'значительно',
  6: 'значительно или очень сильно',
  7: 'очень сильно',
  8: 'очень сильно или абсолютно',
  9: 'абсолютно',
};

/** Короткая подпись под сегментом шкалы (только для основных градаций). */
export const SEGMENT_LABELS: Record<number, string> = {
  1: 'равны',
  2: 'немного',
  3: 'умеренно',
  5: 'значительно',
  7: 'очень сильно',
  9: 'абсолютно',
};

/** Ближайшее значение шкалы Саати (сравнение в логарифмической шкале). */
export function toSaaty(x: number): number {
  if (!Number.isFinite(x) || x <= 0) return 1;
  const lx = Math.log(x);
  let best = 1;
  let bestDist = Infinity;
  for (const v of SAATY_SCALE) {
    const d = Math.abs(Math.log(v) - lx);
    if (d < bestDist - 1e-12) {
      best = v;
      bestDist = d;
    }
  }
  return best;
}

/** Степень превосходства 1…9 (для v < 1 — обратная величина). */
export function intensityOf(v: number): number {
  const s = toSaaty(v);
  return s >= 1 ? Math.round(s) : Math.round(1 / s);
}

/** Слово интенсивности: 3 → «умеренно», 1/5 → «значительно». */
export function intensityWord(v: number): string {
  return INTENSITY[intensityOf(v)];
}

/** Запись значения: 3 → «3», 1/3 → «1/3», 1 → «1». */
export function formatSaaty(v: number): string {
  const s = toSaaty(v);
  return s >= 1 ? String(Math.round(s)) : `1/${Math.round(1 / s)}`;
}

/** Фраза для человека: «Стоимость умеренно важнее, чем Климат» / «… одинаково важны». */
export function saatyPhrase(v: number, left: string, right: string): string {
  const s = toSaaty(v);
  if (s === 1) return `«${left}» и «${right}» одинаково важны`;
  const word = intensityWord(s);
  return s > 1 ? `«${left}» ${word} важнее, чем «${right}»` : `«${right}» ${word} важнее, чем «${left}»`;
}

// ---------- Согласованность ----------
const NBSP = String.fromCharCode(160);
export type CrLevel = 'ok' | 'warn' | 'bad';
export const CR_THRESHOLD = 0.1;

/** Уровень согласованности: до 10 % — норма, до 20 % — небольшие противоречия, выше — противоречиво. */
export function crLevel(cr: number | null | undefined): CrLevel {
  if (cr === null || cr === undefined || !Number.isFinite(cr) || cr <= CR_THRESHOLD + 1e-9) return 'ok';
  if (cr <= 0.2) return 'warn';
  return 'bad';
}

export const CR_STYLE: Record<CrLevel, { color: string; label: string; hint: string }> = {
  ok: { color: 'green', label: 'Оценки согласованы', hint: 'Противоречий нет — веса можно использовать.' },
  warn: {
    color: 'amber',
    label: 'Небольшие противоречия',
    hint: 'Некоторые ответы немного противоречат друг другу. Поправьте отмеченную пару, чтобы CR стал не больше 10 %.',
  },
  bad: {
    color: 'red',
    label: 'Оценки противоречивы',
    hint: 'Ответы заметно противоречат друг другу (например, A важнее B, B важнее C, но C важнее A). Исправьте отмеченную пару.',
  },
};

/** CR в процентах для подписи: 0.034 → «3,4 %». */
export function formatCr(cr: number | null | undefined): string {
  if (cr === null || cr === undefined || !Number.isFinite(cr)) return '—';
  return `${(Math.round(cr * 1000) / 10).toString().replace('.', ',')}${NBSP}%`;
}

// ---------- Иерархия (08 §2) ----------
export interface AhpGroup {
  code: string;
  name: string;
  items: string[];
}
export const AHP_GROUPS: AhpGroup[] = [
  { code: 'cost', name: 'Стоимость и дорога', items: ['trip_cost', 'flight_time'] },
  { code: 'climate', name: 'Климат и море', items: ['climate_comfort', 'beach'] },
  { code: 'impressions', name: 'Впечатления', items: ['culture', 'nature', 'gastronomy', 'nightlife', 'interests_match'] },
  { code: 'comfort', name: 'Безопасность и комфорт', items: ['safety', 'family_friendly'] },
];
export const HOTEL_MATRIX_CODE = 'hotel';
export const GROUPS_MATRIX_CODE = 'groups';
export const HOTEL_ITEMS = CRITERIA.filter((c) => c.level === 'hotel').map((c) => c.code);

export interface MatrixDef {
  code: string;
  title: string;
  items: string[];
  optional?: boolean;
}

export const MATRIX_DEFS: MatrixDef[] = [
  { code: GROUPS_MATRIX_CODE, title: 'Группы критериев', items: AHP_GROUPS.map((g) => g.code) },
  ...AHP_GROUPS.map((g) => ({ code: g.code, title: g.name, items: g.items })),
  { code: HOTEL_MATRIX_CODE, title: 'Отель', items: HOTEL_ITEMS, optional: true },
];

const GROUP_NAMES = new Map(AHP_GROUPS.map((g) => [g.code, g.name]));
/** Название элемента матрицы: группа или критерий. */
export function itemName(code: string, names?: Record<string, string>): string {
  return names?.[code] ?? GROUP_NAMES.get(code) ?? criterionName(code);
}

/** Группа, в которую входит критерий города. */
export function groupOf(criterion: string): AhpGroup | undefined {
  return AHP_GROUPS.find((g) => g.items.includes(criterion));
}

// ---------- Раскладка матриц ----------
export function pairKey(a: string, b: string): string {
  return `${a}|${b}`;
}

/** Все пары (i < j) в порядке строк верхнего треугольника. */
export function pairsOf(items: string[]): [string, string][] {
  const out: [string, string][] = [];
  for (let i = 0; i < items.length; i += 1) for (let j = i + 1; j < items.length; j += 1) out.push([items[i], items[j]]);
  return out;
}

/** Верхний треугольник из словаря пар (недостающие — 1, «одинаково важны»). Обратная пара берётся как 1/x. */
export function upperFromPairs(items: string[], pairs: Record<string, number>): number[][] {
  const upper: number[][] = [];
  for (let i = 0; i < items.length - 1; i += 1) {
    const row: number[] = [];
    for (let j = i + 1; j < items.length; j += 1) {
      const direct = pairs[pairKey(items[i], items[j])];
      const reverse = pairs[pairKey(items[j], items[i])];
      row.push(direct ?? (reverse ? 1 / reverse : 1));
    }
    upper.push(row);
  }
  return upper;
}

/** Словарь пар из верхнего треугольника. */
export function pairsFromUpper(items: string[], upper: number[][] | null | undefined): Record<string, number> {
  const pairs: Record<string, number> = {};
  if (!upper) return pairs;
  for (let i = 0; i < items.length - 1; i += 1) {
    for (let j = i + 1; j < items.length; j += 1) {
      const v = upper[i]?.[j - i - 1];
      if (typeof v === 'number' && Number.isFinite(v) && v > 0) pairs[pairKey(items[i], items[j])] = toSaaty(v);
    }
  }
  return pairs;
}

/** Значение для пары (left, right) с учётом того, что подсказка сервера может прийти «в обратную сторону». */
export function orientValue(value: number, row: string, col: string, left: string, right: string): number | null {
  if (row === left && col === right) return toSaaty(value);
  if (row === right && col === left) return toSaaty(1 / value);
  return null;
}
