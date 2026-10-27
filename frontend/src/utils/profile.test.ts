import { describe, expect, it } from 'vitest';
import { applyDraft, defaultProfile, normalizeProfile } from './profile';

describe('профиль', () => {
  it('по умолчанию — следующий месяц и веса 3', () => {
    const p = defaultProfile(new Date(2026, 11, 5)); // декабрь
    expect(p.constraints.month).toBe(1);
    expect(p.weights.trip_cost).toBe(3);
    expect(p.hotel.weights.stars).toBe(3);
    expect(Object.keys(p.weights)).toHaveLength(11);
  });

  it('applyDraft переносит только распознанные поля', () => {
    const current = defaultProfile(new Date(2026, 0, 1));
    current.constraints.nights = 10;
    const next = applyDraft(
      current,
      {
        constraints: { month: 5, nights: 3, budget_usd: 1500 },
        weights: { beach: 5, culture: 1 },
        interest_categories: ['beach'],
      },
      ['constraints.month', 'constraints.budget_usd', 'weights.beach', 'interest_categories'],
    );
    expect(next.constraints.month).toBe(5);
    expect(next.constraints.budget_usd).toBe(1500);
    expect(next.constraints.nights).toBe(10); // не распознано — осталось
    expect(next.weights.beach).toBe(5);
    expect(next.weights.culture).toBe(3);
    expect(next.interest_categories).toEqual(['beach']);
    expect(next.source).toBe('text');
    expect(current.constraints.month).toBe(2); // исходный объект не изменён
  });

  it('normalizeProfile дополняет недостающие веса нулями', () => {
    const p = normalizeProfile({ weights: { beach: 4 } });
    expect(p.weights.beach).toBe(4);
    expect(p.weights.safety).toBe(0);
  });
});
