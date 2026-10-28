import type { ReactNode } from 'react';
import { Center, Loader } from '@mantine/core';
import type { FeatureFlag } from '../api/types';
import { useAppConfig } from '../config/ConfigContext';
import { NotFoundPage } from '../pages/NotFoundPage';

/** Показывает содержимое только при включённом флаге из /api/config; иначе — 404.
 *  Пока конфигурация загружается, показывается индикатор (чтобы прямая ссылка не мигала «Страница не найдена»). */
export function FeatureGate({ flag, children }: { flag: FeatureFlag; children: ReactNode }) {
  const { isEnabled, loaded, unavailable } = useAppConfig();
  if (!loaded && !unavailable) {
    return (
      <Center py={80}>
        <Loader />
      </Center>
    );
  }
  return isEnabled(flag) ? <>{children}</> : <NotFoundPage />;
}
