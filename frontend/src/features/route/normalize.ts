// Приведение ответа маршрута к единому виду (контракт 08 §4). Форма «маршрута с названиями и координатами»
// и сохранённого в подборке маршрута описана не полностью, поэтому названия и координаты при необходимости
// дополняются из списка достопримечательностей.
import type { Attraction, RouteDay, RoutePlan, RouteStop, RouteUnscheduled } from '../../api/types';

type Loose = Record<string, unknown>;
const isObj = (v: unknown): v is Loose => typeof v === 'object' && v !== null;
const num = (v: unknown): number | null => (typeof v === 'number' && Number.isFinite(v) ? v : null);
const str = (v: unknown): string | undefined => (typeof v === 'string' ? v : undefined);

function lookupOf(attractions: Attraction[]) {
  const map = new Map(attractions.map((a) => [a.id, a]));
  return (id: number) => map.get(id);
}

function stopOf(raw: Loose, find: (id: number) => Attraction | undefined): RouteStop | null {
  const nested = isObj(raw.attraction) ? raw.attraction : null;
  const id = num(raw.id) ?? num(raw.attraction_id) ?? (nested ? num(nested.id) : null);
  if (id === null) return null;
  const a = find(id);
  return {
    id,
    name: str(raw.name) ?? (nested ? str(nested.name) : undefined) ?? a?.name,
    lat: num(raw.lat) ?? num(raw.latitude) ?? (nested ? num(nested.latitude) : null) ?? a?.latitude ?? null,
    lon: num(raw.lon) ?? num(raw.longitude) ?? (nested ? num(nested.longitude) : null) ?? a?.longitude ?? null,
    arrive: str(raw.arrive) ?? str(raw.arrive_time) ?? '',
    depart: str(raw.depart) ?? str(raw.depart_time) ?? '',
    travel_min: num(raw.travel_min) ?? 0,
    wait_min: num(raw.wait_min) ?? undefined,
    duration_min: num(raw.duration_min) ?? a?.visit_duration_min ?? undefined,
    category: (str(raw.category_name) ?? (nested && isObj(nested.category) ? nested.category : undefined) ?? a?.category ?? raw.category) as RouteStop['category'],
  };
}

export function normalizeRoute(raw: unknown, attractions: Attraction[] = []): RoutePlan | null {
  if (!isObj(raw)) return null;
  const find = lookupOf(attractions);
  const daysRaw = Array.isArray(raw.days) ? raw.days.filter(isObj) : [];
  const days: RouteDay[] = daysRaw.map((d, i) => {
    const items = (Array.isArray(d.items) ? d.items.filter(isObj) : []).map((s) => stopOf(s, find)).filter((s): s is RouteStop => s !== null);
    const visit = num(d.visit_min) ?? items.reduce((s, x) => s + (x.duration_min ?? 0), 0);
    const travel = num(d.travel_min) ?? items.reduce((s, x) => s + x.travel_min, 0);
    return {
      day: num(d.day) ?? num(d.day_no) ?? i + 1,
      date: str(d.date) ?? null,
      weekday: str(d.weekday) ?? null,
      items,
      travel_min: travel,
      visit_min: visit,
      free_min: num(d.free_min) ?? 0,
    };
  });
  const unscheduled: RouteUnscheduled[] = (Array.isArray(raw.unscheduled) ? raw.unscheduled.filter(isObj) : [])
    .map((u): RouteUnscheduled | null => {
      const id = num(u.id) ?? num(u.attraction_id);
      if (id === null) return null;
      return { id, name: str(u.name) ?? find(id)?.name, reason: str(u.reason) ?? 'no_time', reason_text: str(u.reason_text) };
    })
    .filter((u): u is RouteUnscheduled => u !== null);
  const startRaw = isObj(raw.start) ? raw.start : null;
  const start = startRaw && num(startRaw.lat) !== null && num(startRaw.lon) !== null
    ? { lat: num(startRaw.lat) as number, lon: num(startRaw.lon) as number, name: str(startRaw.name) }
    : null;
  return {
    start,
    days: days.sort((a, b) => a.day - b.day),
    unscheduled,
    total_score: num(raw.total_score) ?? undefined,
    algorithm: str(raw.algorithm),
  };
}

/** id всех мест, вошедших в маршрут (в порядке посещения). */
export function scheduledIds(plan: RoutePlan): number[] {
  return plan.days.flatMap((d) => d.items.map((i) => i.id));
}
