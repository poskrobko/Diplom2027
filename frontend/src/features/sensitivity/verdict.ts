// Выводы анализа чувствительности простыми словами (контракт 08 §3).
import type { SensitivityCriterion } from '../../api/types';
import { criterionName } from '../../data/criteria';
import { formatPercent } from '../../utils/format';

/** Запас устойчивости, начиная с которого критерий считается «устойчивым» (08 §3). */
export const MARGIN_OK = 0.05;

export interface StabilityVerdict {
  stable: boolean;
  title: string;
  text: string;
  weakest: SensitivityCriterion | null;
}

/** Общий вывод: «Рекомендация устойчива» или «чувствительна к весу …». */
export function stabilityVerdict(
  criteria: SensitivityCriterion[],
  stability: number,
  leaderName: string,
  nameOf: (code: string) => string = criterionName,
): StabilityVerdict {
  const active = criteria.filter((c) => c.weight > 0);
  if (active.length === 0) {
    return { stable: true, title: 'Недостаточно данных', text: 'Нет критериев с ненулевым весом.', weakest: null };
  }
  const weakest = [...active].sort((a, b) => a.margin - b.margin || a.code.localeCompare(b.code))[0];
  const sensitive = active.filter((c) => c.margin < MARGIN_OK);
  if (sensitive.length === 0) {
    return {
      stable: true,
      title: 'Рекомендация устойчива',
      text: `${leaderName} остаётся лучшим вариантом, даже если важность любого критерия заметно изменить (больше чем на 5 процентных пунктов).`,
      weakest,
    };
  }
  const names = sensitive
    .sort((a, b) => a.margin - b.margin)
    .slice(0, 3)
    .map((c) => `«${nameOf(c.code)}»`)
    .join(', ');
  return {
    stable: false,
    title: `Рекомендация чувствительна к весу ${names}`,
    text: `Достаточно немного изменить важность ${sensitive.length > 1 ? 'этих критериев' : 'этого критерия'}, и лидером может стать другой город. Индекс устойчивости ${formatPercent(stability)} — доля критериев с запасом не меньше 5 процентных пунктов.`,
    weakest,
  };
}

/** Пояснение к строке «торнадо»: в каких пределах веса лидер не меняется и кто его сменит. */
export function intervalText(
  c: SensitivityCriterion,
  leaderName: string,
  cityName: (id: number) => string,
  nameOf: (code: string) => string = criterionName,
): string {
  const parts = [
    `${leaderName} остаётся лидером, пока вес «${nameOf(c.code)}» от ${formatPercent(c.low)} до ${formatPercent(c.high)} (сейчас ${formatPercent(c.weight)}).`,
  ];
  if (c.leader_below !== null && c.leader_below !== undefined && c.low > 0.0001) {
    parts.push(`Если снизить вес — лидером станет ${cityName(c.leader_below)}.`);
  }
  if (c.leader_above !== null && c.leader_above !== undefined && c.high < 0.9999) {
    parts.push(`Если повысить — ${cityName(c.leader_above)}.`);
  }
  return parts.join(' ');
}

/** Цвет полосы: узкий запас — красный, средний — янтарный, большой — зелёный. */
export function marginColor(margin: number): string {
  if (margin < MARGIN_OK) return '#B3261E';
  if (margin < 0.15) return '#FAA300';
  return '#2F7D4F';
}
