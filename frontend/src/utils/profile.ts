// Работа с профилем предпочтений на клиенте: значения по умолчанию, применение черновика из текста.
import type { ProfileDraft, ProfileInput } from '../api/types';
import { CITY_CRITERIA, HOTEL_CRITERIA } from '../data/criteria';
import { PROFILE_DEFAULTS } from '../data/reference';

export function defaultProfile(today = new Date()): ProfileInput {
  const nextMonth = ((today.getMonth() + 1) % 12) + 1;
  return {
    name: 'Мой профиль',
    source: 'form',
    constraints: {
      month: nextMonth,
      nights: PROFILE_DEFAULTS.nights,
      adults: PROFILE_DEFAULTS.adults,
      children: PROFILE_DEFAULTS.children,
      budget_usd: null,
      visa_free_only: false,
      max_flight_hours: null,
      preferred_climate: null,
      excluded_country_ids: [],
    },
    weights: Object.fromEntries(CITY_CRITERIA.map((c) => [c.code, PROFILE_DEFAULTS.city_weight])),
    interests_text: '',
    interest_categories: [],
    hotel: {
      weights: Object.fromEntries(HOTEL_CRITERIA.map((c) => [c.code, PROFILE_DEFAULTS.hotel_weight])),
      min_stars: null,
      amenities: [],
    },
  };
}

/** Дополняет профиль с сервера недостающими полями (например, если критерий добавлен позже). */
export function normalizeProfile(input: Partial<ProfileInput> | null | undefined): ProfileInput {
  const base = defaultProfile();
  if (!input) return base;
  return {
    name: input.name ?? base.name,
    source: input.source ?? base.source,
    constraints: { ...base.constraints, ...(input.constraints ?? {}) },
    weights: { ...Object.fromEntries(CITY_CRITERIA.map((c) => [c.code, 0])), ...(input.weights ?? {}) },
    interests_text: input.interests_text ?? '',
    interest_categories: input.interest_categories ?? [],
    hotel: {
      weights: { ...Object.fromEntries(HOTEL_CRITERIA.map((c) => [c.code, 0])), ...(input.hotel?.weights ?? {}) },
      min_stars: input.hotel?.min_stars ?? null,
      amenities: input.hotel?.amenities ?? [],
    },
  };
}

/** Применяет распознанные поля черновика к анкете. Нераспознанные поля анкеты сохраняются. */
export function applyDraft(current: ProfileInput, draft: ProfileDraft, recognized: string[]): ProfileInput {
  // Поле распознано, если указан его путь или путь родителя (например, «weights» целиком).
  const has = (path: string) => recognized.some((r) => r === path || path.startsWith(r + '.'));
  const next: ProfileInput = structuredClone(current);
  const dc = draft.constraints ?? {};
  for (const key of Object.keys(dc) as (keyof typeof dc)[]) {
    if (has(`constraints.${key}`) && dc[key] !== undefined) {
      (next.constraints as unknown as Record<string, unknown>)[key] = dc[key];
    }
  }
  for (const [code, value] of Object.entries(draft.weights ?? {})) {
    if (has(`weights.${code}`)) next.weights[code] = value;
  }
  if (has('interests_text') && typeof draft.interests_text === 'string') next.interests_text = draft.interests_text;
  if (has('interest_categories') && draft.interest_categories) next.interest_categories = [...draft.interest_categories];
  const dh = draft.hotel ?? {};
  for (const [code, value] of Object.entries(dh.weights ?? {})) {
    if (has(`hotel.weights.${code}`)) next.hotel.weights[code] = value;
  }
  if (has('hotel.min_stars') && dh.min_stars !== undefined) next.hotel.min_stars = dh.min_stars;
  if (has('hotel.amenities') && dh.amenities) next.hotel.amenities = [...dh.amenities];
  next.source = 'text';
  return next;
}

/** Человекочитаемые подписи путей из ParseResult.recognized. */
export const PATH_LABELS: Record<string, string> = {
  'constraints.month': 'Месяц поездки',
  'constraints.nights': 'Количество ночей',
  'constraints.adults': 'Взрослые',
  'constraints.children': 'Дети',
  'constraints.budget_usd': 'Бюджет',
  'constraints.visa_free_only': 'Только без визы',
  'constraints.max_flight_hours': 'Максимальное время перелёта',
  'constraints.preferred_climate': 'Желаемый климат',
  'constraints.excluded_country_ids': 'Исключённые страны',
  interests_text: 'Интересы (текст)',
  interest_categories: 'Категории интересов',
  'hotel.min_stars': 'Минимальная звёздность',
  'hotel.amenities': 'Удобства отеля',
};
