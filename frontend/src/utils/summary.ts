import type { ProfileConstraints } from '../api/types';
import { formatMoney, formatNights, formatTravelers, inMonth } from './format';

/** Краткое описание условий поездки: «в июле · 7 ночей · 2 взрослых · бюджет до 2 500 $». */
export function profileSummary(p: { constraints?: Partial<ProfileConstraints> } | null | undefined): string {
  const c = p?.constraints;
  if (!c || !c.month) return '';
  const parts = [inMonth(c.month)];
  if (c.nights) parts.push(formatNights(c.nights));
  if (c.adults) parts.push(formatTravelers(c.adults, c.children ?? 0));
  if (c.budget_usd) parts.push(`бюджет до ${formatMoney(c.budget_usd)}`);
  if (c.visa_free_only) parts.push('без визы');
  return parts.join(' · ');
}
