import { useMemo } from 'react';
import { Anchor, Card, Group, Skeleton, Stack, Text, Title } from '@mantine/core';
import { IconMap } from '@tabler/icons-react';
import { useQueries, useQuery } from '@tanstack/react-query';
import { Link } from 'react-router';
import { api } from '../../api/client';
import type { CityDetail, CityShort, Page } from '../../api/types';
import { formatHours, formatMoney } from '../../utils/format';
import { LegendItem, MapView, type MapMarker } from './MapView';

type CityWithCoords = CityShort & { latitude?: number | null; longitude?: number | null };

/** Координаты городов: в CityShort (контракт 03) их нет, поэтому при отсутствии берём из карточек городов (кэшируются). */
function useCityPoints() {
  const list = useQuery({
    queryKey: ['catalog', 'cities', 'map'],
    queryFn: () => api.get<Page<CityWithCoords>>('/catalog/cities', { page: 1, page_size: 100 }),
    staleTime: 10 * 60_000,
  });
  const items = list.data?.items ?? [];
  const missing = items.filter((c) => typeof c.latitude !== 'number' || typeof c.longitude !== 'number');
  const details = useQueries({
    queries: missing.map((c) => ({
      queryKey: ['catalog', 'city', c.id],
      queryFn: () => api.get<CityDetail>(`/catalog/cities/${c.id}`),
      staleTime: 10 * 60_000,
    })),
  });
  const pending = list.isPending || details.some((d) => d.isPending);
  const points = items
    .map((c) => {
      if (typeof c.latitude === 'number' && typeof c.longitude === 'number') return { city: c, lat: c.latitude, lon: c.longitude };
      const d = details.find((q) => q.data?.id === c.id)?.data;
      return d ? { city: c, lat: d.latitude, lon: d.longitude } : null;
    })
    .filter((p): p is { city: CityWithCoords; lat: number; lon: number } => p !== null);
  return { points, pending, error: list.error };
}

/** Карта городов каталога (флаг catalog_map). */
export function CatalogMap() {
  const { points, pending, error } = useCityPoints();
  const markers = useMemo<MapMarker[]>(
    () =>
      points.map(({ city, lat, lon }) => ({
        id: `city-${city.id}`,
        lat,
        lon,
        kind: 'city',
        label: `${city.name} (${city.country.name})`,
        popup: (
          <Stack gap={2} miw={180}>
            <Text fw={700}>{city.name}</Text>
            <Text fz="xs" c="dimmed">
              {city.country.name}
            </Text>
            <Text fz="xs">
              Перелёт {formatHours(city.flight_hours)} · расходы {formatMoney(city.avg_daily_cost_byn)} в день
            </Text>
            <Anchor component={Link} to={`/catalog/cities/${city.id}`} fz="sm" fw={700}>
              Открыть город
            </Anchor>
          </Stack>
        ),
      })),
    [points],
  );

  if (error) return null;
  return (
    <Card>
      <Stack gap="sm">
        <Group gap="sm">
          <IconMap size={22} color="var(--c-primary-strong)" />
          <Title order={2} fz={22}>
            Направления на карте
          </Title>
        </Group>
        <Text c="dimmed" fz="sm">
          Нажмите на значок города, чтобы увидеть основные сведения и перейти к его странице.
        </Text>
        {pending && markers.length === 0 ? (
          <Skeleton height={420} radius="lg" />
        ) : (
          <MapView markers={markers} height={420} legend={<LegendItem kind="city" label="Город каталога" />} />
        )}
      </Stack>
    </Card>
  );
}
