import type { ProfileDraft } from '../../api/types';
import { criterionName, WEIGHT_LABELS } from '../../data/criteria';
import { amenityName, categoryName, climateName } from '../../data/reference';
import { formatHours, formatMoney, formatNights, monthName } from '../../utils/format';
import { PATH_LABELS } from '../../utils/profile';

function getAt(draft: ProfileDraft, path: string): unknown {
  return path
    .split('.')
    .reduce<unknown>((obj, key) => (obj && typeof obj === 'object' ? (obj as Record<string, unknown>)[key] : undefined), draft);
}

const weightText = (v: unknown) => (typeof v === 'number' ? `${v} — ${WEIGHT_LABELS[v] ?? ''}` : '—');

/** Распознанное поле черновика → «подпись: значение» для показа пользователю. */
export function describeRecognized(path: string, draft: ProfileDraft): { label: string; value: string } {
  const v = getAt(draft, path);
  if (path.startsWith('weights.')) return { label: `Важность: ${criterionName(path.slice(8))}`, value: weightText(v) };
  if (path.startsWith('hotel.weights.')) return { label: `Отель: ${criterionName(path.slice(14))}`, value: weightText(v) };
  const label = PATH_LABELS[path] ?? path;
  let value: string;
  switch (path) {
    case 'constraints.month':
      value = typeof v === 'number' ? monthName(v, 'nominative', true) : '—';
      break;
    case 'constraints.nights':
      value = typeof v === 'number' ? formatNights(v) : '—';
      break;
    case 'constraints.budget_usd':
      value = typeof v === 'number' ? formatMoney(v) : 'не ограничен';
      break;
    case 'constraints.max_flight_hours':
      value = typeof v === 'number' ? formatHours(v) : 'не ограничено';
      break;
    case 'constraints.visa_free_only':
      value = v ? 'да' : 'нет';
      break;
    case 'constraints.preferred_climate':
      value = typeof v === 'string' ? climateName(v) : 'любой';
      break;
    case 'interest_categories':
      value = Array.isArray(v) && v.length ? v.map((c) => categoryName(String(c))).join(', ') : '—';
      break;
    case 'hotel.amenities':
      value = Array.isArray(v) && v.length ? v.map((c) => amenityName(String(c))).join(', ') : '—';
      break;
    case 'hotel.min_stars':
      value = typeof v === 'number' ? `от ${v}★` : 'любая';
      break;
    default:
      value = Array.isArray(v) ? v.join(', ') : v === null || v === undefined ? '—' : String(v);
  }
  return { label, value };
}
