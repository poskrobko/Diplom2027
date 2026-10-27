import type { ReactNode } from 'react';
import type { FeatureFlag } from '../api/types';
import { useAppConfig } from '../config/ConfigContext';
import { NotFoundPage } from '../pages/NotFoundPage';

/** Показывает содержимое только при включённом флаге из /api/config; иначе — 404. */
export function FeatureGate({ flag, children }: { flag: FeatureFlag; children: ReactNode }) {
  const { isEnabled } = useAppConfig();
  return isEnabled(flag) ? <>{children}</> : <NotFoundPage />;
}
