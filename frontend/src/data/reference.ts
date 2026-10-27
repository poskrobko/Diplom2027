// Копия shared/reference.json (контракт 01-domain.md §6) — справочники для анкеты и форм
// без лишних запросов. Синхронность проверяет src/data/shared-sync.test.ts.
import type { ClimateCode, VisaRegime } from '../api/types';

export interface CodeName<T extends string = string> {
  code: T;
  name: string;
}

export const ATTRACTION_CATEGORIES: CodeName[] = [
  { code: 'museum', name: 'Музеи' },
  { code: 'history', name: 'История и архитектура' },
  { code: 'religion', name: 'Храмы и святыни' },
  { code: 'nature', name: 'Природа и парки' },
  { code: 'beach', name: 'Пляжи' },
  { code: 'viewpoint', name: 'Смотровые площадки' },
  { code: 'entertainment', name: 'Развлечения' },
  { code: 'food', name: 'Гастрономия и рынки' },
  { code: 'nightlife', name: 'Ночная жизнь' },
  { code: 'shopping', name: 'Шопинг' },
  { code: 'family', name: 'Для детей' },
  { code: 'active', name: 'Активный отдых' },
];

export const AMENITIES: CodeName[] = [
  { code: 'wifi', name: 'Wi‑Fi' },
  { code: 'breakfast', name: 'Завтрак' },
  { code: 'pool', name: 'Бассейн' },
  { code: 'parking', name: 'Парковка' },
  { code: 'beach_access', name: 'Свой пляж' },
  { code: 'spa', name: 'СПА' },
  { code: 'gym', name: 'Спортзал' },
  { code: 'family_rooms', name: 'Семейные номера' },
  { code: 'airport_shuttle', name: 'Трансфер из аэропорта' },
  { code: 'kitchen', name: 'Кухня в номере' },
];

export const VISA_REGIMES: CodeName<VisaRegime>[] = [
  { code: 'none', name: 'Без визы' },
  { code: 'on_arrival', name: 'Виза по прибытии' },
  { code: 'evisa', name: 'Электронная виза' },
  { code: 'required', name: 'Нужна виза' },
];

export interface ClimateInfo extends CodeName<ClimateCode> {
  min_temp_c: number;
  max_temp_c: number;
}

export const CLIMATES: ClimateInfo[] = [
  { code: 'hot', name: 'Жарко', min_temp_c: 27, max_temp_c: 35 },
  { code: 'warm', name: 'Тепло', min_temp_c: 21, max_temp_c: 27 },
  { code: 'mild', name: 'Умеренно', min_temp_c: 14, max_temp_c: 21 },
  { code: 'cool', name: 'Прохладно', min_temp_c: 0, max_temp_c: 14 },
];

export const PROFILE_DEFAULTS = { nights: 7, adults: 2, children: 0, city_weight: 3, hotel_weight: 3 } as const;

/** Флаги функций (shared/features.json): названия для будущих пунктов меню дипломной редакции. */
export const FEATURE_NAMES: Record<string, string> = {
  saw: 'Метод SAW',
  vikor: 'Метод VIKOR и сводный рейтинг',
  ahp: 'Попарные сравнения (МАИ)',
  sensitivity: 'Анализ чувствительности',
  route: 'Маршрут по дням',
  ai_explanation: 'Обоснование подборки от языковой модели',
  profile_learning: 'Обучение профиля по оценкам',
  multi_profiles: 'Несколько профилей и история',
  selection_compare: 'Сравнение подборок',
  kb_import: 'Импорт справочника из файла',
  osm_lookup: 'Поиск объекта в OpenStreetMap',
  kb_completeness: 'Контроль полноты базы знаний',
  catalog_map: 'Карта в каталоге',
};

const lookup = (list: CodeName[]) => {
  const m = new Map(list.map((x) => [x.code, x.name]));
  return (code: string) => m.get(code) ?? code;
};
export const categoryName = lookup(ATTRACTION_CATEGORIES);
export const amenityName = lookup(AMENITIES);
export const visaName = lookup(VISA_REGIMES);
export const climateName = lookup(CLIMATES);
