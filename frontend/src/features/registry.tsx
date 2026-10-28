// Реестр дипломных функций клиента (контракт 00 §4, 08 §12): каждая функция — отдельный модуль со своими
// маршрутами, пунктами меню и вкладками, видимый только при включённом флаге из GET /api/config.
// При EDITION=coursework все флаги выключены: пункты меню и вкладки не показываются, маршруты отдают 404.
// Встраивание в общие страницы (кнопки, вкладки, блоки) — через src/features/slots.tsx.
import { lazy, type ComponentType, type ReactNode } from 'react';
import type { RouteObject } from 'react-router';
import { IconChecklist, IconFileImport, IconUsersGroup } from '@tabler/icons-react';
import type { FeatureFlag, Role } from '../api/types';
import { RequireRole } from '../auth/RequireRole';
import { FeatureGate } from './FeatureGate';

export interface FeatureNavItem {
  label: string;
  to: string;
  /** null — доступно всем, включая гостя */
  role: Role | null;
  icon?: ComponentType<{ size?: number; stroke?: number }>;
  /** Где показывается пункт: в шапке (по умолчанию) или кнопкой в разделе базы знаний/администрирования. */
  placement?: 'header' | 'kb' | 'admin';
}

/** Дополнительная вкладка раздела «База знаний». */
export interface FeatureKbTab {
  value: string;
  label: string;
  icon: ComponentType<{ size?: number; stroke?: number }>;
  element: ReactNode;
}

export interface FeatureModule {
  flag: FeatureFlag;
  nav?: FeatureNavItem[];
  routes?: RouteObject[];
  kbTabs?: FeatureKbTab[];
}

function page<K extends string>(loader: () => Promise<Record<K, ComponentType>>, name: K) {
  return lazy(() => loader().then((m) => ({ default: m[name] })));
}

const ProfilesPage = page(() => import('./multi_profiles/ProfilesPage'), 'ProfilesPage');
const PreferencesPage = page(() => import('../pages/preferences/PreferencesPage'), 'PreferencesPage');
const SensitivityPage = page(() => import('./sensitivity/SensitivityPage'), 'SensitivityPage');
const ComparePage = page(() => import('./selection_compare/ComparePage'), 'ComparePage');
const ImportTab = page(() => import('./kb_import/ImportTab'), 'ImportTab');
const CompletenessTab = page(() => import('./kb_completeness/CompletenessTab'), 'CompletenessTab');

export const FEATURE_MODULES: FeatureModule[] = [
  {
    flag: 'multi_profiles',
    nav: [{ label: 'Мои профили', to: '/profiles', role: 'tourist', icon: IconUsersGroup }],
    routes: [
      { path: 'profiles', element: <RequireRole role="tourist"><ProfilesPage /></RequireRole> },
      // Мастер работает с выбранным профилем; «new» — новый профиль.
      { path: 'preferences/:id', element: <RequireRole role="tourist"><PreferencesPage /></RequireRole> },
    ],
  },
  {
    flag: 'sensitivity',
    routes: [{ path: 'results/:runId/sensitivity', element: <RequireRole role="tourist"><SensitivityPage /></RequireRole> }],
  },
  {
    flag: 'selection_compare',
    routes: [{ path: 'selections/compare', element: <RequireRole role="tourist"><ComparePage /></RequireRole> }],
  },
  {
    flag: 'kb_import',
    kbTabs: [{ value: 'import', label: 'Импорт', icon: IconFileImport, element: <ImportTab /> }],
  },
  {
    flag: 'kb_completeness',
    kbTabs: [{ value: 'completeness', label: 'Полнота', icon: IconChecklist, element: <CompletenessTab /> }],
  },
];

/** Маршруты всех модулей, обёрнутые проверкой флага. */
export function featureRoutes(): RouteObject[] {
  return FEATURE_MODULES.flatMap((m) =>
    (m.routes ?? []).map((r) => ({ ...r, element: <FeatureGate flag={m.flag}>{r.element}</FeatureGate> }) as RouteObject),
  );
}
