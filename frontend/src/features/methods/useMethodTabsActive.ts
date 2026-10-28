// Показываются ли на странице результатов вкладки методов (флаги saw, vikor).
import type { FeatureFlag, RecommendationRun, RunDiplomaExtras } from '../../api/types';
import { useAppConfig } from '../../config/ConfigContext';

/** Коды методов запуска, если показываются вкладки методов; иначе null. */
export function useMethodTabsActive(run: RecommendationRun & RunDiplomaExtras): string[] | null {
  const { isEnabled } = useAppConfig();
  const codes = (run.methods ?? []).map((m) => m.code).filter((c) => c === 'topsis' || isEnabled(c as FeatureFlag));
  return (isEnabled('saw') || isEnabled('vikor')) && codes.length > 1 ? codes : null;
}
