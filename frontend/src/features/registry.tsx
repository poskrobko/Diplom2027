// Реестр дипломных функций клиента (контракт 00 §4): каждая функция — отдельный модуль со своими
// маршрутами и пунктами меню, видимый только при включённом флаге из GET /api/config.
// В редакции «курсовая» реестр пуст. Пример будущего модуля:
//   { flag: 'selection_compare', nav: [{ label: 'Сравнение подборок', to: '/compare', role: 'tourist', icon: IconScale }],
//     routes: [{ path: 'compare', element: <ComparePage /> }] }
import type { ComponentType } from 'react';
import type { RouteObject } from 'react-router';
import type { FeatureFlag, Role } from '../api/types';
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

export interface FeatureModule {
  flag: FeatureFlag;
  nav?: FeatureNavItem[];
  routes?: RouteObject[];
}

export const FEATURE_MODULES: FeatureModule[] = [];

/** Маршруты всех модулей, обёрнутые проверкой флага. */
export function featureRoutes(): RouteObject[] {
  return FEATURE_MODULES.flatMap((m) =>
    (m.routes ?? []).map((r) => ({ ...r, element: <FeatureGate flag={m.flag}>{r.element}</FeatureGate> }) as RouteObject),
  );
}
