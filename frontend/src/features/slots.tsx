// Точки встраивания дипломных функций в общие страницы. Каждая точка проверяет флаг из /api/config:
// при выключенном флаге возвращает исходное содержимое (или ничего), поэтому в редакции coursework
// интерфейс не меняется, а код дипломных модулей даже не загружается (React.lazy).
import { lazy, Suspense, useState, type ReactNode } from 'react';
import { Button, Skeleton, Tabs } from '@mantine/core';
import { IconBed, IconChartDots3, IconRoute } from '@tabler/icons-react';
import { Link } from 'react-router';
import type { CityDetail, FeatureFlag, RecommendationRun, RunDiplomaExtras, SelectionDiploma, WeightMode } from '../api/types';
import { LoadingState } from '../components/states';
import { useAppConfig } from '../config/ConfigContext';
import type { RenderRanking } from './methods/MethodTabs';
import { useMethodTabsActive } from './methods/useMethodTabsActive';
import type { OsmLookupProps } from './osm_lookup/OsmLookupButton';
import type { RouteTabProps } from './route/RouteTab';

const AhpWeightsStep = lazy(() => import('./ahp/AhpWeightsStep').then((m) => ({ default: m.AhpWeightsStep })));
const MethodTabs = lazy(() => import('./methods/MethodTabs').then((m) => ({ default: m.MethodTabs })));
const AiExplanation = lazy(() => import('./ai_explanation/AiExplanation').then((m) => ({ default: m.AiExplanation })));
const RouteTab = lazy(() => import('./route/RouteTab').then((m) => ({ default: m.RouteTab })));
const SelectionRoute = lazy(() => import('./route/SelectionRoute').then((m) => ({ default: m.SelectionRoute })));
const SelectionRating = lazy(() => import('./profile_learning/SelectionRating').then((m) => ({ default: m.SelectionRating })));
const OsmLookupButton = lazy(() => import('./osm_lookup/OsmLookupButton').then((m) => ({ default: m.OsmLookupButton })));
const CatalogMap = lazy(() => import('./catalog_map/CatalogMap').then((m) => ({ default: m.CatalogMap })));
const CityObjectsMap = lazy(() => import('./catalog_map/CityObjectsMap').then((m) => ({ default: m.CityObjectsMap })));

function useFlag(flag: FeatureFlag): boolean {
  return useAppConfig().isEnabled(flag);
}

// ---------- Мастер предпочтений: шаг «Важность» (ahp) ----------
export function WeightStepSlot(props: {
  profileId: number | null;
  initialMode: WeightMode | null;
  onModeChange: (mode: WeightMode) => void;
  ensureProfile: () => Promise<number | null>;
  direct: ReactNode;
}) {
  if (!useFlag('ahp')) return <>{props.direct}</>;
  return (
    <Suspense fallback={<LoadingState variant="table" count={4} />}>
      <AhpWeightsStep {...props} />
    </Suspense>
  );
}

// ---------- Результаты: вкладки методов (saw, vikor) ----------
export function MethodTabsSlot({
  run,
  topsis,
  renderRanking,
}: {
  run: RecommendationRun & RunDiplomaExtras;
  topsis: ReactNode;
  renderRanking: RenderRanking;
}) {
  const on = useMethodTabsActive(run);
  if (!on) return <>{topsis}</>;
  return (
    <Suspense fallback={<LoadingState />}>
      <MethodTabs run={run} topsis={topsis} renderRanking={renderRanking} />
    </Suspense>
  );
}

// ---------- Результаты: обоснование языковой моделью (ai_explanation) ----------
export function ExplanationSlot({ runId, template, fallback }: { runId: number; template: string; fallback: ReactNode }) {
  if (!useFlag('ai_explanation')) return <>{fallback}</>;
  return (
    <Suspense fallback={fallback}>
      <AiExplanation runId={runId} template={template} />
    </Suspense>
  );
}

// ---------- Результаты: кнопка «Анализ чувствительности» (sensitivity) ----------
export function SensitivityButton({ runId, disabled }: { runId: number; disabled?: boolean }) {
  if (!useFlag('sensitivity')) return null;
  return (
    <Button component={Link} to={`/results/${runId}/sensitivity`} variant="light" leftSection={<IconChartDots3 size={18} />} disabled={disabled}>
      Анализ чувствительности
    </Button>
  );
}

// ---------- Подбор в городе: вкладка «Маршрут» (route) ----------
export function CityPickTabsSlot({ base, route }: { base: ReactNode; route: RouteTabProps }) {
  const enabled = useFlag('route');
  const [tab, setTab] = useState<string>('pick');
  if (!enabled) return <>{base}</>;
  return (
    <Tabs value={tab} onChange={(v) => v && setTab(v)} keepMounted>
      <Tabs.List mb="lg">
        <Tabs.Tab value="pick" leftSection={<IconBed size={18} />}>
          Отель и места
        </Tabs.Tab>
        <Tabs.Tab value="route" leftSection={<IconRoute size={18} />}>
          Маршрут
        </Tabs.Tab>
      </Tabs.List>
      <Tabs.Panel value="pick">{base}</Tabs.Panel>
      <Tabs.Panel value="route">
        {tab === 'route' && (
          <Suspense fallback={<LoadingState />}>
            <RouteTab {...route} />
          </Suspense>
        )}
      </Tabs.Panel>
    </Tabs>
  );
}

// ---------- Карточка подборки: маршрут (route) и оценка (profile_learning) ----------
export function SelectionExtrasSlot({ selection }: { selection: SelectionDiploma }) {
  const { isEnabled } = useAppConfig();
  const route = isEnabled('route') && Boolean(selection.route);
  const rating = isEnabled('profile_learning');
  if (!route && !rating) return null;
  return (
    <Suspense fallback={<Skeleton height={240} radius="lg" />}>
      {route && <SelectionRoute selection={selection} />}
      {rating && <SelectionRating selection={selection} />}
    </Suspense>
  );
}

// ---------- Формы базы знаний: «Найти в OpenStreetMap» (osm_lookup) ----------
export function OsmLookupSlot(props: OsmLookupProps) {
  if (!useFlag('osm_lookup')) return null;
  return (
    <Suspense fallback={null}>
      <OsmLookupButton {...props} />
    </Suspense>
  );
}

// ---------- Каталог: карта городов и карта объектов города (catalog_map) ----------
export function CatalogMapSlot() {
  if (!useFlag('catalog_map')) return null;
  return (
    <Suspense fallback={<Skeleton height={480} radius="lg" />}>
      <CatalogMap />
    </Suspense>
  );
}

export function CityMapPanel({ city }: { city: CityDetail }) {
  return (
    <Suspense fallback={<Skeleton height={480} radius="lg" />}>
      <CityObjectsMap city={city} />
    </Suspense>
  );
}
