// Подписи и вычисления для маршрута по дням (контракт 08 §4).
import type { RouteDay, RoutePlan } from '../../api/types';
import { SERIES } from '../../components/charts/palette';
import { plural } from '../../utils/format';

const NBSP = ' ';

/** «10:05» → 605 минут от полуночи; некорректная строка — null. */
export function parseClock(value: string | null | undefined): number | null {
  if (!value) return null;
  const m = /^(\d{1,2}):(\d{2})/.exec(value.trim());
  if (!m) return null;
  const h = Number(m[1]);
  const min = Number(m[2]);
  if (h > 23 || min > 59) return null;
  return h * 60 + min;
}

/** «10:05:00» → «10:05». */
export function formatClock(value: string | null | undefined): string {
  const t = parseClock(value);
  if (t === null) return '—';
  return `${String(Math.floor(t / 60)).padStart(2, '0')}:${String(t % 60).padStart(2, '0')}`;
}

/** Интервал посещения «10:05–11:35». */
export function timeRange(arrive: string | null | undefined, depart: string | null | undefined): string {
  return `${formatClock(arrive)}–${formatClock(depart)}`;
}

/** Минуты в «1 ч 10 мин», «45 мин», «0 мин». */
export function formatMinutes(minutes: number | null | undefined): string {
  if (minutes === null || minutes === undefined || !Number.isFinite(minutes) || minutes <= 0) return `0${NBSP}мин`;
  const total = Math.round(minutes);
  const h = Math.floor(total / 60);
  const m = total % 60;
  if (!h) return `${m}${NBSP}мин`;
  return m ? `${h}${NBSP}ч ${m}${NBSP}мин` : `${h}${NBSP}ч`;
}

/** Подпись перехода: «12 мин в пути» или «рядом» для нулевого перехода. */
export function travelLabel(minutes: number | null | undefined): string {
  if (!minutes || minutes <= 0) return 'рядом, без перехода';
  return `${formatMinutes(minutes)} в пути`;
}

/** Загрузка дня в процентах: доля посещений и переходов от суммарного времени дня. */
export function dayLoadPercent(day: Pick<RouteDay, 'travel_min' | 'visit_min' | 'free_min'>): number {
  const total = day.travel_min + day.visit_min + day.free_min;
  if (total <= 0) return 0;
  return Math.round(((day.travel_min + day.visit_min) / total) * 100);
}

/** «01.07» из «2027-07-01». */
function shortDate(iso: string | null | undefined): string | null {
  if (!iso) return null;
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso);
  return m ? `${m[3]}.${m[2]}` : null;
}

/** «День 1 · Чт, 01.07» (без даты — «День 1»). */
export function dayTitle(day: Pick<RouteDay, 'day' | 'date' | 'weekday'>): string {
  const date = shortDate(day.date);
  const tail = [day.weekday, date].filter(Boolean).join(', ');
  return tail ? `День ${day.day} · ${tail}` : `День ${day.day}`;
}

export const UNSCHEDULED_REASONS: Record<string, string> = {
  closed: 'Закрыто в дни поездки',
  no_time: 'Не хватило времени в днях поездки',
  no_coordinates: 'Нет координат — нельзя рассчитать переходы',
};

export function reasonText(reason: string): string {
  return UNSCHEDULED_REASONS[reason] ?? 'Не удалось включить в маршрут';
}

/** Цвет дня маршрута — из категориальной палитры графиков (по кругу). */
export function dayColor(index: number): string {
  return SERIES[((index % SERIES.length) + SERIES.length) % SERIES.length];
}

/** Цвет текста поверх заливки: тёмный на светлых оттенках, белый на тёмных (по относительной яркости WCAG). */
export function textOn(hex: string): string {
  const m = /^#?([0-9a-f]{6})$/i.exec(hex.trim());
  if (!m) return '#2E1F14';
  const n = parseInt(m[1], 16);
  const channel = (c: number) => {
    const s = c / 255;
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  };
  const lum = 0.2126 * channel((n >> 16) & 255) + 0.7152 * channel((n >> 8) & 255) + 0.0722 * channel(n & 255);
  // Контраст с белым (1.05 / (L + 0.05)) против контраста с тёмным #2E1F14 (L ≈ 0.016).
  const withWhite = 1.05 / (lum + 0.05);
  const withInk = (lum + 0.05) / (0.016 + 0.05);
  return withWhite >= withInk ? '#FFFFFF' : '#2E1F14';
}

/** Итог маршрута: «7 дней · 23 места · в пути 5 ч 10 мин». */
export function routeSummary(plan: Pick<RoutePlan, 'days'>): string {
  const days = plan.days.length;
  const stops = plan.days.reduce((s, d) => s + d.items.length, 0);
  const travel = plan.days.reduce((s, d) => s + d.travel_min, 0);
  return [
    `${days}${NBSP}${plural(days, ['день', 'дня', 'дней'])}`,
    `${stops}${NBSP}${plural(stops, ['место', 'места', 'мест'])}`,
    `в пути ${formatMinutes(travel)}`,
  ].join(' · ');
}
