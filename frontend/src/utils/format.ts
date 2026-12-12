// Форматирование чисел, денег, дат и склонения для интерфейса на русском языке.

const NBSP = String.fromCharCode(160); // неразрывный пробел

/** Склонение существительного после числа: plural(5, ['ночь', 'ночи', 'ночей']) → 'ночей'. */
export function plural(n: number, forms: readonly [string, string, string]): string {
  const abs = Math.abs(Math.trunc(n));
  const mod10 = abs % 10;
  const mod100 = abs % 100;
  if (!Number.isInteger(n)) return forms[1]; // дробные: «2,5 часа»
  if (mod10 === 1 && mod100 !== 11) return forms[0];
  if (mod10 >= 2 && mod10 <= 4 && (mod100 < 12 || mod100 > 14)) return forms[1];
  return forms[2];
}

/** Число с пробелами-разделителями разрядов и запятой: 12345.6 → «12 345,6». */
export function formatNumber(value: number, maxFractionDigits = 1): string {
  if (!Number.isFinite(value)) return '—';
  const factor = 10 ** maxFractionDigits;
  const rounded = Math.round(value * factor) / factor;
  const negative = rounded < 0;
  const [intPart, fracPart] = Math.abs(rounded).toFixed(maxFractionDigits).split('.');
  const grouped = intPart.replace(/\B(?=(\d{3})+(?!\d))/g, NBSP);
  const frac = fracPart ? fracPart.replace(/0+$/, '') : '';
  return `${negative ? '−' : ''}${grouped}${frac ? ',' + frac : ''}`;
}

/** Знак белорусского рубля ещё не включён в Unicode: символ личной области, его рисует шрифт byn-sign. */
export const BYN_SIGN = '\uE000';

/** Деньги в белорусских рублях со знаком рубля после числа. Округление до целых. */
export function formatMoney(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—';
  return `${formatNumber(Math.round(value), 0)}${NBSP}${BYN_SIGN}`;
}

export const MONTHS_NOMINATIVE = [
  'январь', 'февраль', 'март', 'апрель', 'май', 'июнь',
  'июль', 'август', 'сентябрь', 'октябрь', 'ноябрь', 'декабрь',
] as const;
export const MONTHS_GENITIVE = [
  'января', 'февраля', 'марта', 'апреля', 'мая', 'июня',
  'июля', 'августа', 'сентября', 'октября', 'ноября', 'декабря',
] as const;
export const MONTHS_PREPOSITIONAL = [
  'январе', 'феврале', 'марте', 'апреле', 'мае', 'июне',
  'июле', 'августе', 'сентябре', 'октябре', 'ноябре', 'декабре',
] as const;
export const MONTHS_SHORT = ['янв', 'фев', 'мар', 'апр', 'май', 'июн', 'июл', 'авг', 'сен', 'окт', 'ноя', 'дек'] as const;

export type MonthCase = 'nominative' | 'genitive' | 'prepositional' | 'short';

/** Название месяца (1–12) в нужном падеже. */
export function monthName(month: number, grammaticalCase: MonthCase = 'nominative', capitalize = false): string {
  const index = month - 1;
  if (!Number.isInteger(month) || index < 0 || index > 11) return '—';
  const table = {
    nominative: MONTHS_NOMINATIVE,
    genitive: MONTHS_GENITIVE,
    prepositional: MONTHS_PREPOSITIONAL,
    short: MONTHS_SHORT,
  }[grammaticalCase];
  const name = table[index];
  return capitalize ? name.charAt(0).toUpperCase() + name.slice(1) : name;
}

/** «в июле» */
export function inMonth(month: number): string {
  return `в${NBSP}${monthName(month, 'prepositional')}`;
}

/** «7 ночей», «1 ночь», «3 ночи» */
export function formatNights(n: number): string {
  return `${n}${NBSP}${plural(n, ['ночь', 'ночи', 'ночей'])}`;
}

/** «2 взрослых и 1 ребёнок», «1 взрослый» */
export function formatTravelers(adults: number, children = 0): string {
  const a = `${adults}${NBSP}${plural(adults, ['взрослый', 'взрослых', 'взрослых'])}`;
  if (!children) return a;
  return `${a} и ${children}${NBSP}${plural(children, ['ребёнок', 'ребёнка', 'детей'])}`;
}

/** «5 человек», «2 человека» */
export function formatPeople(n: number): string {
  return `${n}${NBSP}${plural(n, ['человек', 'человека', 'человек'])}`;
}

/** Балл TOPSIS 0–1 → проценты 0–100 (целое). */
export function scoreToPercent(score: number | null | undefined): number {
  if (score === null || score === undefined || !Number.isFinite(score)) return 0;
  return Math.max(0, Math.min(100, Math.round(score * 100)));
}

/** «61 из 100» */
export function formatScore(score: number | null | undefined): string {
  return `${scoreToPercent(score)} из 100`;
}

/** Доля 0–1 → «77 %». */
export function formatPercent(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return '—';
  return `${Math.round(value * 100)}${NBSP}%`;
}

/** Часы перелёта: 3.5 → «3,5 ч». */
export function formatHours(hours: number | null | undefined): string {
  if (hours === null || hours === undefined || !Number.isFinite(hours)) return '—';
  return `${formatNumber(hours, 1)}${NBSP}ч`;
}

/** Длительность в минутах: 90 → «1 ч 30 мин». */
export function formatDuration(minutes: number | null | undefined): string {
  if (!minutes || minutes <= 0) return '—';
  const h = Math.floor(minutes / 60);
  const m = Math.round(minutes % 60);
  if (!h) return `${m}${NBSP}мин`;
  return m ? `${h}${NBSP}ч ${m}${NBSP}мин` : `${h}${NBSP}ч`;
}

/** Температура: 24.5 → «+24,5 °C». */
export function formatTemp(t: number | null | undefined): string {
  if (t === null || t === undefined || !Number.isFinite(t)) return '—';
  const sign = t > 0 ? '+' : '';
  return `${sign}${formatNumber(t, 1)}${NBSP}°C`;
}

/** Расстояние: 1.25 → «1,3 км». */
export function formatKm(km: number | null | undefined): string {
  if (km === null || km === undefined || !Number.isFinite(km)) return '—';
  return `${formatNumber(km, 1)}${NBSP}км`;
}

function pad(n: number): string {
  return String(n).padStart(2, '0');
}

/** ISO-дата → «27.10.2026». */
export function formatDate(iso: string | null | undefined): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return `${pad(d.getDate())}.${pad(d.getMonth() + 1)}.${d.getFullYear()}`;
}

/** ISO-дата → «27.10.2026, 14:05». */
export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return '—';
  return `${formatDate(iso)}, ${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

/** Размер файла: 1536 → «1,5 КБ». */
export function formatBytes(bytes: number | null | undefined): string {
  if (bytes === null || bytes === undefined || !Number.isFinite(bytes)) return '—';
  const units = ['Б', 'КБ', 'МБ', 'ГБ'];
  let value = bytes;
  let i = 0;
  while (value >= 1024 && i < units.length - 1) {
    value /= 1024;
    i += 1;
  }
  return `${formatNumber(value, i === 0 ? 0 : 1)}${NBSP}${units[i]}`;
}

/** Название подборки по умолчанию (контракт 03 §8): «Анталья, июль — 7 ночей». */
export function defaultSelectionTitle(city: string, month: number, nights: number): string {
  return `${city}, ${monthName(month)} — ${formatNights(nights)}`;
}
