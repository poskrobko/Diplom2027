import { describe, expect, it } from 'vitest';
import {
  defaultSelectionTitle,
  formatBytes,
  formatDate,
  formatDuration,
  formatHours,
  formatMoney,
  formatNights,
  formatNumber,
  formatPercent,
  formatScore,
  formatTemp,
  formatTravelers,
  inMonth,
  monthName,
  plural,
  scoreToPercent,
} from './format';

// Неразрывный пробел заменяем обычным, чтобы ожидания читались естественно.
const s = (text: string) => text.split(String.fromCharCode(160)).join(' ');

describe('plural', () => {
  const forms = ['ночь', 'ночи', 'ночей'] as const;
  it.each([
    [1, 'ночь'], [2, 'ночи'], [4, 'ночи'], [5, 'ночей'], [11, 'ночей'], [12, 'ночей'], [14, 'ночей'],
    [21, 'ночь'], [22, 'ночи'], [25, 'ночей'], [101, 'ночь'], [111, 'ночей'], [0, 'ночей'],
  ])('%i → %s', (n, expected) => {
    expect(plural(n, forms)).toBe(expected);
  });
});

describe('formatNights', () => {
  it('склоняет «ночь»', () => {
    expect(s(formatNights(7))).toBe('7 ночей');
    expect(s(formatNights(1))).toBe('1 ночь');
    expect(s(formatNights(3))).toBe('3 ночи');
    expect(s(formatNights(21))).toBe('21 ночь');
    expect(s(formatNights(14))).toBe('14 ночей');
  });
});

describe('formatMoney', () => {
  it('разделяет разряды и ставит знак рубля после числа', () => {
    expect(s(formatMoney(1850))).toBe('1 850 \uE000');
    expect(s(formatMoney(990))).toBe('990 \uE000');
    expect(s(formatMoney(100000))).toBe('100 000 \uE000');
    expect(s(formatMoney(1234567))).toBe('1 234 567 \uE000');
  });
  it('округляет до целых', () => {
    expect(s(formatMoney(1949.6))).toBe('1 950 \uE000');
  });
  it('пустые значения — прочерк', () => {
    expect(formatMoney(null)).toBe('—');
    expect(formatMoney(undefined)).toBe('—');
    expect(formatMoney(Number.NaN)).toBe('—');
  });
});

describe('formatNumber', () => {
  it('использует запятую и убирает лишние нули', () => {
    expect(s(formatNumber(12345.6))).toBe('12 345,6');
    expect(formatNumber(3.0)).toBe('3');
    expect(formatNumber(0.25, 2)).toBe('0,25');
    expect(formatNumber(-2.5)).toBe('−2,5');
  });
});

describe('месяцы', () => {
  it('именительный падеж', () => {
    expect(monthName(1)).toBe('январь');
    expect(monthName(7, 'nominative', true)).toBe('Июль');
  });
  it('родительный падеж', () => {
    expect(monthName(5, 'genitive')).toBe('мая');
    expect(monthName(3, 'genitive')).toBe('марта');
  });
  it('предложный падеж', () => {
    expect(monthName(5, 'prepositional')).toBe('мае');
    expect(s(inMonth(7))).toBe('в июле');
    expect(s(inMonth(8))).toBe('в августе');
  });
  it('краткая форма', () => {
    expect(monthName(9, 'short')).toBe('сен');
  });
  it('неверный номер месяца', () => {
    expect(monthName(0)).toBe('—');
    expect(monthName(13)).toBe('—');
  });
});

describe('балл', () => {
  it('переводит в проценты', () => {
    expect(scoreToPercent(0.6134)).toBe(61);
    expect(scoreToPercent(0.615)).toBe(62);
    expect(scoreToPercent(1)).toBe(100);
    expect(scoreToPercent(0)).toBe(0);
    expect(scoreToPercent(null)).toBe(0);
  });
  it('подпись «из 100»', () => {
    expect(formatScore(0.57)).toBe('57 из 100');
  });
  it('процент доли', () => {
    expect(s(formatPercent(0.77))).toBe('77 %');
  });
});

describe('прочее', () => {
  it('состав группы', () => {
    expect(s(formatTravelers(2, 1))).toBe('2 взрослых и 1 ребёнок');
    expect(s(formatTravelers(1))).toBe('1 взрослый');
    expect(s(formatTravelers(2, 3))).toBe('2 взрослых и 3 ребёнка');
    expect(s(formatTravelers(4, 5))).toBe('4 взрослых и 5 детей');
  });
  it('часы, температура, длительность, размер', () => {
    expect(s(formatHours(3.5))).toBe('3,5 ч');
    expect(s(formatTemp(24.5))).toBe('+24,5 °C');
    expect(s(formatTemp(-3))).toBe('−3 °C');
    expect(s(formatDuration(90))).toBe('1 ч 30 мин');
    expect(s(formatDuration(45))).toBe('45 мин');
    expect(s(formatBytes(1536))).toBe('1,5 КБ');
  });
  it('дата', () => {
    expect(formatDate('2026-10-27T12:00:00')).toBe('27.10.2026');
    expect(formatDate(null)).toBe('—');
  });
  it('название подборки по умолчанию', () => {
    expect(s(defaultSelectionTitle('Анталья', 7, 7))).toBe('Анталья, июль — 7 ночей');
  });
});
