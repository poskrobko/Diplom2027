import { describe, expect, it } from 'vitest';
import { normalizeAhp } from './ahp/api';
import {
  crLevel,
  formatCr,
  formatSaaty,
  intensityWord,
  orientValue,
  pairKey,
  pairsFromUpper,
  pairsOf,
  saatyPhrase,
  SAATY_SCALE,
  toSaaty,
  upperFromPairs,
} from './ahp/saaty';
import { markerSvg } from './catalog_map/markers';
import { completenessRows, percentColor } from './kb_completeness/rows';
import { kendallVerdict, methodName, rankSpread } from './methods/agreement';
import { normalizeMethodRun } from './methods/api';
import {
  dayColor,
  dayLoadPercent,
  dayTitle,
  formatClock,
  formatMinutes,
  parseClock,
  reasonText,
  routeSummary,
  textOn,
  timeRange,
  travelLabel,
} from './route/format';
import { normalizeRoute, scheduledIds } from './route/normalize';
import { relativeGoodness } from './selection_compare/radar';
import { intervalText, marginColor, stabilityVerdict } from './sensitivity/verdict';
import { initialWhatIfWeights, normalizeWeights, rankDelta, sameWeights } from './sensitivity/weights';
import type { Attraction, SensitivityCriterion } from '../api/types';

const NB = ' ';

describe('шкала Саати', () => {
  it('содержит 17 значений от 9 до 1/9', () => {
    expect(SAATY_SCALE).toHaveLength(17);
    expect(SAATY_SCALE[0]).toBe(9);
    expect(SAATY_SCALE[8]).toBe(1);
    expect(SAATY_SCALE[16]).toBeCloseTo(1 / 9);
  });

  it('приводит произвольное число к ближайшему значению шкалы', () => {
    expect(toSaaty(0.3333)).toBeCloseTo(1 / 3);
    expect(toSaaty(4.4)).toBe(4);
    expect(toSaaty(12)).toBe(9);
    expect(toSaaty(0)).toBe(1);
    expect(toSaaty(Number.NaN)).toBe(1);
  });

  it('записывает значения дробью', () => {
    expect(formatSaaty(3)).toBe('3');
    expect(formatSaaty(1 / 3)).toBe('1/3');
    expect(formatSaaty(0.2)).toBe('1/5');
    expect(formatSaaty(1)).toBe('1');
  });

  it('подписывает интенсивность словами', () => {
    expect(intensityWord(2)).toBe('немного');
    expect(intensityWord(3)).toBe('умеренно');
    expect(intensityWord(1 / 5)).toBe('значительно');
    expect(intensityWord(7)).toBe('очень сильно');
    expect(intensityWord(1 / 9)).toBe('абсолютно');
  });

  it('строит понятную фразу в обе стороны', () => {
    expect(saatyPhrase(3, 'Стоимость', 'Климат')).toBe('«Стоимость» умеренно важнее, чем «Климат»');
    expect(saatyPhrase(1 / 5, 'Стоимость', 'Климат')).toBe('«Климат» значительно важнее, чем «Стоимость»');
    expect(saatyPhrase(1, 'А', 'Б')).toBe('«А» и «Б» одинаково важны');
  });
});

describe('согласованность (CR)', () => {
  it('определяет уровень и цвет', () => {
    expect(crLevel(0)).toBe('ok');
    expect(crLevel(0.1)).toBe('ok');
    expect(crLevel(0.15)).toBe('warn');
    expect(crLevel(0.35)).toBe('bad');
    expect(crLevel(null)).toBe('ok');
  });

  it('форматирует CR в процентах', () => {
    expect(formatCr(0.034)).toBe(`3,4${NB}%`);
    expect(formatCr(0.1)).toBe(`10${NB}%`);
    expect(formatCr(undefined)).toBe('—');
  });
});

describe('раскладка матриц МАИ', () => {
  const items = ['cost', 'climate', 'impressions', 'comfort'];

  it('перечисляет пары верхнего треугольника', () => {
    expect(pairsOf(items)).toHaveLength(6);
    expect(pairsOf(['a', 'b'])).toEqual([['a', 'b']]);
  });

  it('собирает верхний треугольник и разбирает его обратно', () => {
    const pairs = { [pairKey('cost', 'climate')]: 3, [pairKey('cost', 'impressions')]: 1 / 2, [pairKey('comfort', 'impressions')]: 4 };
    const upper = upperFromPairs(items, pairs);
    expect(upper).toHaveLength(3);
    expect(upper[0]).toEqual([3, 1 / 2, 1]);
    expect(upper[1]).toEqual([1, 1]);
    // Пара задана «наоборот» (comfort|impressions) — в треугольник попадает обратная величина.
    expect(upper[2][0]).toBeCloseTo(1 / 4);
    const back = pairsFromUpper(items, upper);
    expect(back[pairKey('cost', 'climate')]).toBe(3);
    expect(back[pairKey('impressions', 'comfort')]).toBeCloseTo(1 / 4);
  });

  it('ориентирует подсказку сервера под пару интерфейса', () => {
    expect(orientValue(0.5, 'cost', 'climate', 'cost', 'climate')).toBeCloseTo(0.5);
    expect(orientValue(0.5, 'climate', 'cost', 'cost', 'climate')).toBe(2);
    expect(orientValue(3, 'x', 'y', 'cost', 'climate')).toBeNull();
  });

  it('разбирает ответ сервера в разных формах', () => {
    const state = normalizeAhp({
      matrices: [{ code: 'groups', items: ['cost', 'climate'], upper: [[3]] }],
      result: {
        matrices: [{ code: 'groups', weights: { cost: 0.75, climate: 0.25 }, lambda_max: 2, ci: 0, cr: 0, consistent: true, suggestion: null }],
        global_weights: { trip_cost: 0.5 },
        consistent: true,
      },
    });
    expect(state.pairs.groups[pairKey('cost', 'climate')]).toBe(3);
    expect(state.result?.matrices[0].weights.cost).toBe(0.75);
    expect(state.hotelUsed).toBe(false);

    const flat = normalizeAhp({
      comparisons: [{ matrix_code: 'hotel', row_code: 'stars', col_code: 'rating', value: 5 }],
      matrices: [{ code: 'hotel', weights: { stars: 0.8, rating: 0.2 }, cr: 0.2, consistent: false, suggestion: { row: 'stars', col: 'rating', current: 5, recommended: 2 } }],
      global_weights: { beach: 1 },
      consistent: false,
    });
    expect(flat.pairs.hotel[pairKey('stars', 'rating')]).toBe(5);
    expect(flat.result?.consistent).toBe(false);
    expect(flat.result?.matrices[0].suggestion?.recommended).toBe(2);
    expect(flat.hotelUsed).toBe(true);

    expect(normalizeAhp(null)).toEqual({ pairs: {}, result: null, hotelUsed: false, names: {} });

    // Пустой шаблон сервера: upper и weights — null, названия — в hierarchy и item_names.
    const empty = normalizeAhp({
      weight_mode: 'direct',
      hierarchy: { groups: [{ code: 'cost', name: 'Стоимость и дорога', criteria: [{ code: 'trip_cost', name: 'Стоимость поездки' }] }] },
      matrices: [{ code: 'hotel', items: ['stars', 'rating'], item_names: { stars: 'Звёздность' }, upper: null, weights: null, cr: null }],
      global_weights: null,
    });
    expect(empty.result).toBeNull();
    expect(empty.weightMode).toBe('direct');
    expect(empty.names).toMatchObject({ cost: 'Стоимость и дорога', trip_cost: 'Стоимость поездки', stars: 'Звёздность' });
    expect(empty.hotelUsed).toBe(false);
  });
});

describe('время маршрута', () => {
  it('разбирает и форматирует время', () => {
    expect(parseClock('10:05')).toBe(605);
    expect(parseClock('9:05:00')).toBe(545);
    expect(parseClock('25:00')).toBeNull();
    expect(parseClock(null)).toBeNull();
    expect(formatClock('9:05:00')).toBe('09:05');
    expect(timeRange('10:05', '11:35')).toBe('10:05–11:35');
  });

  it('форматирует минуты и переходы', () => {
    expect(formatMinutes(70)).toBe(`1${NB}ч 10${NB}мин`);
    expect(formatMinutes(45)).toBe(`45${NB}мин`);
    expect(formatMinutes(120)).toBe(`2${NB}ч`);
    expect(formatMinutes(0)).toBe(`0${NB}мин`);
    expect(travelLabel(12)).toBe(`12${NB}мин в пути`);
    expect(travelLabel(0)).toBe('рядом, без перехода');
  });

  it('подписывает день и загрузку', () => {
    expect(dayTitle({ day: 1, date: '2027-07-01', weekday: 'Чт' })).toBe('День 1 · Чт, 01.07');
    expect(dayTitle({ day: 2, date: null, weekday: null })).toBe('День 2');
    expect(dayLoadPercent({ travel_min: 70, visit_min: 300, free_min: 110 })).toBe(77);
    expect(dayLoadPercent({ travel_min: 0, visit_min: 0, free_min: 0 })).toBe(0);
  });

  it('объясняет причины и подводит итог', () => {
    expect(reasonText('closed')).toBe('Закрыто в дни поездки');
    expect(reasonText('no_coordinates')).toContain('Нет координат');
    expect(reasonText('unknown')).toBe('Не удалось включить в маршрут');
    const plan = {
      days: [
        { day: 1, items: [{ id: 1, arrive: '', depart: '', travel_min: 10 }], travel_min: 40, visit_min: 100, free_min: 0 },
        { day: 2, items: [], travel_min: 30, visit_min: 0, free_min: 480 },
      ],
    };
    expect(routeSummary(plan)).toBe(`2${NB}дня · 1${NB}место · в пути 1${NB}ч 10${NB}мин`);
  });

  it('выбирает цвет дня и контрастный текст', () => {
    expect(dayColor(0)).toBe('#2a78d6');
    expect(dayColor(8)).toBe(dayColor(0));
    expect(textOn('#FE5D26')).toBe('#2E1F14'); // правило 05-design: на основном оранжевом — тёмный текст
    expect(textOn('#2a78d6')).toBe('#FFFFFF');
    expect(textOn('#eda100')).toBe('#2E1F14');
    expect(textOn('не цвет')).toBe('#2E1F14');
  });
});

describe('разбор маршрута', () => {
  const attraction = { id: 7, name: 'Саграда Фамилия', latitude: 41.4, longitude: 2.17, visit_duration_min: 90, category: { code: 'religion', name: 'Храмы и святыни' } } as Attraction;

  it('дополняет названия и координаты из списка мест', () => {
    const plan = normalizeRoute(
      {
        days: [{ day: 1, date: '2027-07-01', weekday: 'Чт', items: [{ id: 7, arrive: '10:05', depart: '11:35', travel_min: 35 }], travel_min: 35, visit_min: 90, free_min: 355 }],
        unscheduled: [{ id: 9, reason: 'closed' }],
        algorithm: 'greedy+2opt',
      },
      [attraction],
    );
    expect(plan?.days[0].items[0].name).toBe('Саграда Фамилия');
    expect(plan?.days[0].items[0].lat).toBe(41.4);
    expect(plan?.unscheduled[0].reason).toBe('closed');
    expect(plan && scheduledIds(plan)).toEqual([7]);
  });

  it('понимает форму сохранённой подборки (attraction_id, arrive_time)', () => {
    const plan = normalizeRoute({ days: [{ day_no: 2, items: [{ attraction_id: 7, arrive_time: '12:00:00', depart_time: '13:30:00', travel_min: 5 }] }] }, [attraction]);
    expect(plan?.days[0].day).toBe(2);
    expect(plan?.days[0].items[0].arrive).toBe('12:00:00');
    expect(plan?.days[0].visit_min).toBe(90);
    expect(normalizeRoute(null)).toBeNull();
  });
});

describe('сводный рейтинг', () => {
  it('объясняет W Кендалла словами', () => {
    expect(kendallVerdict(0.87).level).toBe('high');
    expect(kendallVerdict(0.87).title).toContain('0,87');
    expect(kendallVerdict(0.6).level).toBe('medium');
    expect(kendallVerdict(0.2).level).toBe('low');
    expect(kendallVerdict(undefined).level).toBe('low');
  });

  it('считает разброс мест и названия методов', () => {
    expect(rankSpread({ topsis: 1, saw: 1, vikor: 3 })).toBe(2);
    expect(rankSpread({ topsis: 2 })).toBe(0);
    expect(methodName('vikor')).toBe('VIKOR');
    expect(methodName('electre')).toBe('ELECTRE');
  });

  it('приводит рейтинг метода к объекту', () => {
    const r = normalizeMethodRun([{ rank: 1, score: 0.7, city: { id: 1, name: 'Прага', country: { id: 1, name: 'Чехия' } } }], 'saw');
    expect(r.code).toBe('saw');
    expect(r.results[0].strengths).toEqual([]);
    expect(r.results[0].values).toEqual([]);
  });
});

describe('анализ чувствительности', () => {
  const crit = (code: string, weight: number, margin: number): SensitivityCriterion => ({
    code,
    weight,
    low: weight - margin,
    high: weight + margin + 0.1,
    leader_below: 7,
    leader_above: 9,
    margin,
  });

  it('делает вывод об устойчивости', () => {
    const stable = stabilityVerdict([crit('culture', 0.3, 0.1), crit('beach', 0.2, 0.2)], 1, 'Анталья');
    expect(stable.stable).toBe(true);
    expect(stable.title).toBe('Рекомендация устойчива');
    const weak = stabilityVerdict([crit('culture', 0.3, 0.02), crit('beach', 0.2, 0.2)], 0.5, 'Анталья');
    expect(weak.stable).toBe(false);
    expect(weak.title).toBe('Рекомендация чувствительна к весу «Культура и история»');
    expect(weak.weakest?.code).toBe('culture');
  });

  it('описывает интервал устойчивости', () => {
    const text = intervalText(crit('culture', 0.27, 0.09), 'Анталья', (id) => (id === 7 ? 'Прага' : 'Рим'));
    expect(text).toContain(`от 18${NB}%`);
    expect(text).toContain('лидером станет Прага');
    expect(text).toContain('Рим');
    expect(marginColor(0.01)).toBe('#B3261E');
    expect(marginColor(0.3)).toBe('#2F7D4F');
  });

  it('готовит веса для «Что если»', () => {
    const criteria = [
      { code: 'trip_cost', name: 'Стоимость', direction: 'min' as const, weight: 0.6667 },
      { code: 'beach', name: 'Пляж', direction: 'max' as const, weight: 0.3333 },
    ];
    expect(initialWhatIfWeights(criteria, { trip_cost: 4, beach: 2 })).toEqual({ trip_cost: 4, beach: 2 });
    // Веса МАИ (оценки 0–5 профиля им не соответствуют) — приводятся к шкале 0–5 относительно максимального.
    expect(initialWhatIfWeights(criteria, { trip_cost: 1, beach: 5 })).toEqual({ trip_cost: 5, beach: 2 });
    expect(initialWhatIfWeights(criteria, null)).toEqual({ trip_cost: 5, beach: 2 });
    expect(normalizeWeights({ a: 1, b: 3 })).toEqual({ a: 0.25, b: 0.75 });
    expect(rankDelta(3, 1)).toBe(2);
    expect(rankDelta(undefined, 1)).toBe(0);
    expect(sameWeights({ a: 1 }, { a: 1, b: 0 })).toBe(true);
    expect(sameWeights({ a: 1 }, { a: 2 })).toBe(false);
  });
});

describe('сравнение подборок и полнота', () => {
  it('нормализует значения для радара с учётом направления', () => {
    expect(relativeGoodness({ '1': 1000, '2': 2000 }, 'min')).toEqual({ '1': 1, '2': 0.5 });
    expect(relativeGoodness({ '1': 4, '2': 8, '3': null }, 'max')).toEqual({ '1': 0.5, '2': 1, '3': 0 });
  });

  it('разбирает отчёт о полноте', () => {
    const rows = completenessRows({
      items: [
        { city: { id: 1, name: 'Рим', country: { id: 4, name: 'Италия' } }, percent: 75, issues: [{ code: 'climate_missing', text: 'Нет климата за 3 месяца' }] },
        { city: 'Прага', city_id: 2, percent: 100, issues: [] },
      ],
    });
    expect(rows[0]).toMatchObject({ id: 1, name: 'Рим', country: 'Италия', percent: 75 });
    expect(rows[1]).toMatchObject({ id: 2, name: 'Прага', percent: 100 });
    expect(percentColor(100)).toBe('green');
    expect(percentColor(80)).toBe('amber');
    expect(percentColor(40)).toBe('red');
  });

  it('рисует маркер с номером и экранирует текст', () => {
    const svg = markerSvg('stop', '#2a78d6', 3);
    expect(svg).toContain('>3</text>');
    expect(svg).toContain('fill="#FFFFFF"');
    expect(markerSvg('hotel', '#FAA300')).toContain('stroke="#2E1F14"');
  });
});
