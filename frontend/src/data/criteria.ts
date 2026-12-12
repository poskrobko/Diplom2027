// Копия shared/criteria.json (контракт 01-domain.md §2, §4) — подсказки в анкете и подписи,
// когда справочник с сервера ещё не загружен. Синхронность проверяет src/data/shared-sync.test.ts.
import type { CriterionDirection, CriterionLevel, CriterionValueSource } from '../api/types';

export interface CriterionInfo {
  code: string;
  name: string;
  description: string;
  level: CriterionLevel;
  direction: CriterionDirection;
  value_source: CriterionValueSource;
  sort_order: number;
}

export const CRITERIA: CriterionInfo[] = [
  { code: 'trip_cost', name: 'Стоимость поездки', description: 'Оценка полной стоимости: перелёт из Минска, проживание и ежедневные расходы на всю группу', level: 'city', direction: 'min', value_source: 'computed', sort_order: 1 },
  { code: 'climate_comfort', name: 'Климат в выбранный месяц', description: 'Насколько погода в выбранный месяц соответствует желаемому климату (0–10)', level: 'city', direction: 'max', value_source: 'computed', sort_order: 2 },
  { code: 'beach', name: 'Пляжный отдых', description: 'Качество пляжей с поправкой на температуру моря в выбранный месяц (0–10)', level: 'city', direction: 'max', value_source: 'expert', sort_order: 3 },
  { code: 'culture', name: 'Культура и история', description: 'Музеи, архитектура, исторические места (0–10)', level: 'city', direction: 'max', value_source: 'expert', sort_order: 4 },
  { code: 'nature', name: 'Природа', description: 'Парки, горы, природные достопримечательности (0–10)', level: 'city', direction: 'max', value_source: 'expert', sort_order: 5 },
  { code: 'gastronomy', name: 'Гастрономия', description: 'Местная кухня, рестораны, рынки (0–10)', level: 'city', direction: 'max', value_source: 'expert', sort_order: 6 },
  { code: 'nightlife', name: 'Ночная жизнь', description: 'Бары, клубы, вечерние развлечения (0–10)', level: 'city', direction: 'max', value_source: 'expert', sort_order: 7 },
  { code: 'safety', name: 'Безопасность', description: 'Общий уровень безопасности для туриста (0–10)', level: 'city', direction: 'max', value_source: 'expert', sort_order: 8 },
  { code: 'family_friendly', name: 'Отдых с детьми', description: 'Насколько город удобен для отдыха с детьми (0–10)', level: 'city', direction: 'max', value_source: 'expert', sort_order: 9 },
  { code: 'interests_match', name: 'Соответствие интересам', description: 'Смысловая близость достопримечательностей города к вашим интересам, рассчитанная интеллектуальным сервисом (0–10)', level: 'city', direction: 'max', value_source: 'ai', sort_order: 10 },
  { code: 'flight_time', name: 'Время перелёта', description: 'Время в пути из Минска в одну сторону, часы', level: 'city', direction: 'min', value_source: 'catalog', sort_order: 11 },
  { code: 'price_per_night', name: 'Цена за ночь', description: 'Стоимость номера за ночь, \uE000', level: 'hotel', direction: 'min', value_source: 'catalog', sort_order: 21 },
  { code: 'stars', name: 'Звёздность', description: 'Категория отеля, 1–5 звёзд', level: 'hotel', direction: 'max', value_source: 'catalog', sort_order: 22 },
  { code: 'rating', name: 'Рейтинг гостей', description: 'Средняя оценка гостей, 0–10', level: 'hotel', direction: 'max', value_source: 'catalog', sort_order: 23 },
  { code: 'distance_center', name: 'Расстояние до центра', description: 'Расстояние до центра города, км', level: 'hotel', direction: 'min', value_source: 'catalog', sort_order: 24 },
  { code: 'amenities_match', name: 'Нужные удобства', description: 'Доля желаемых удобств, которые есть в отеле', level: 'hotel', direction: 'max', value_source: 'computed', sort_order: 25 },
];

export const CITY_CRITERIA = CRITERIA.filter((c) => c.level === 'city');
export const HOTEL_CRITERIA = CRITERIA.filter((c) => c.level === 'hotel');
export const EXPERT_CRITERIA = CRITERIA.filter((c) => c.value_source === 'expert');

const byCode = new Map(CRITERIA.map((c) => [c.code, c]));
export function criterionName(code: string): string {
  return byCode.get(code)?.name ?? code;
}
export function criterionInfo(code: string): CriterionInfo | undefined {
  return byCode.get(code);
}

/** Подсказки к шкале важности 0–5 в анкете. */
export const WEIGHT_LABELS: Record<number, string> = {
  0: 'Не важно',
  1: 'Почти не важно',
  2: 'Немного важно',
  3: 'Важно',
  4: 'Очень важно',
  5: 'Решающее значение',
};
