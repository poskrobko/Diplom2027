import { z } from 'zod';

// Правила валидации профиля — контракт 01-domain.md §1.
const weight = z.number().int().min(0).max(5);
const atLeastOne = (w: Record<string, number>) => Object.values(w).some((v) => v > 0);

export const profileSchema = z.object({
  name: z.string().trim().min(1, 'Укажите название профиля').max(100, 'Не более 100 символов'),
  source: z.enum(['form', 'text']),
  constraints: z.object({
    month: z.number({ error: 'Выберите месяц' }).int().min(1, 'Выберите месяц').max(12, 'Выберите месяц'),
    nights: z.number({ error: 'Укажите число ночей' }).int('Целое число').min(1, 'От 1 до 30 ночей').max(30, 'От 1 до 30 ночей'),
    adults: z.number({ error: 'Укажите число взрослых' }).int('Целое число').min(1, 'От 1 до 10 взрослых').max(10, 'От 1 до 10 взрослых'),
    children: z.number({ error: 'Укажите число детей' }).int('Целое число').min(0, 'От 0 до 10 детей').max(10, 'От 0 до 10 детей'),
    budget_byn: z.number().min(300, 'Бюджет — от 300 до 300 000 \uE000').max(300000, 'Бюджет — от 300 до 300 000 \uE000').nullable(),
    visa_free_only: z.boolean(),
    max_flight_hours: z.number().min(1, 'От 1 до 24 часов').max(24, 'От 1 до 24 часов').nullable(),
    preferred_climate: z.enum(['hot', 'warm', 'mild', 'cool']).nullable(),
    excluded_country_ids: z.array(z.number()),
  }),
  weights: z.record(z.string(), weight).refine(atLeastOne, 'Отметьте хотя бы один важный критерий (вес больше 0)'),
  interests_text: z.string().max(1000, 'Не более 1000 символов'),
  interest_categories: z.array(z.string()),
  hotel: z.object({
    weights: z.record(z.string(), weight).refine(atLeastOne, 'Отметьте хотя бы один важный критерий отеля'),
    min_stars: z.number().int().min(1).max(5).nullable(),
    amenities: z.array(z.string()),
  }),
});

/** Какие поля проверяются на каждом шаге мастера (индексы шагов Stepper). */
export const STEP_FIELDS = {
  1: ['name', 'constraints'],
  2: ['weights'],
  3: ['interests_text', 'interest_categories'],
  4: ['hotel'],
} as const;

export function stepOfPath(path: string): number {
  if (path.startsWith('constraints') || path === 'name') return 1;
  if (path.startsWith('weights')) return 2;
  if (path.startsWith('interest')) return 3;
  if (path.startsWith('hotel')) return 4;
  return 1;
}
