import { createContext, useContext, useMemo, type ReactNode } from 'react';
import { COURSEWORK_CONFIG, useAppConfigQuery } from '../api/queries/config';
import type { AppConfig, FeatureFlag } from '../api/types';

interface ConfigState {
  config: AppConfig;
  loaded: boolean;
  /** Сервер не ответил на /api/config — работаем с набором курсовой по умолчанию. */
  unavailable: boolean;
  isEnabled: (flag: FeatureFlag) => boolean;
}

const ConfigContext = createContext<ConfigState | null>(null);

/** Загружает GET /api/config; от флагов зависят пункты меню и маршруты дипломных функций. */
export function ConfigProvider({ children }: { children: ReactNode }) {
  const query = useAppConfigQuery();
  const value = useMemo<ConfigState>(() => {
    const config = query.data ?? COURSEWORK_CONFIG;
    return {
      config,
      loaded: query.isSuccess,
      unavailable: query.isError,
      isEnabled: (flag) => config.features[flag] === true,
    };
  }, [query.data, query.isSuccess, query.isError]);
  return <ConfigContext.Provider value={value}>{children}</ConfigContext.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAppConfig(): ConfigState {
  const ctx = useContext(ConfigContext);
  if (!ctx) throw new Error('useAppConfig вне ConfigProvider');
  return ctx;
}
