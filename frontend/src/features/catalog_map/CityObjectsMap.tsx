import { useMemo, useState } from 'react';
import { Card, Chip, Group, Stack, Text } from '@mantine/core';
import type { CityDetail } from '../../api/types';
import { formatDuration, formatMoney, formatNumber } from '../../utils/format';
import { LegendItem, MapView, type MapMarker } from './MapView';

/** Карта отелей и достопримечательностей города (флаг catalog_map). */
export function CityObjectsMap({ city }: { city: CityDetail }) {
  const [layers, setLayers] = useState<string[]>(['hotels', 'attractions']);
  const markers = useMemo<MapMarker[]>(() => {
    const out: MapMarker[] = [];
    if (layers.includes('hotels')) {
      for (const h of city.hotels) {
        if (h.latitude === null || h.longitude === null) continue;
        out.push({
          id: `h-${h.id}`,
          lat: h.latitude,
          lon: h.longitude,
          kind: 'hotel',
          label: `${h.name} · ${h.stars}★`,
          popup: (
            <Stack gap={2} miw={180}>
              <Text fw={700}>{h.name}</Text>
              <Text fz="xs">
                {h.stars}★ · рейтинг {formatNumber(h.rating, 1)} · {formatMoney(h.price_per_night_byn)} за ночь
              </Text>
            </Stack>
          ),
        });
      }
    }
    if (layers.includes('attractions')) {
      for (const a of city.attractions) {
        if (a.latitude === null || a.longitude === null) continue;
        out.push({
          id: `a-${a.id}`,
          lat: a.latitude,
          lon: a.longitude,
          kind: 'attraction',
          label: a.name,
          popup: (
            <Stack gap={2} miw={180}>
              <Text fw={700}>{a.name}</Text>
              <Text fz="xs" c="dimmed">
                {a.category.name} · {formatDuration(a.visit_duration_min)}
              </Text>
              {a.opening_hours && <Text fz="xs">Часы работы: {a.opening_hours}</Text>}
            </Stack>
          ),
        });
      }
    }
    return out;
  }, [city, layers]);

  const noCoords =
    city.hotels.filter((h) => h.latitude === null || h.longitude === null).length +
    city.attractions.filter((a) => a.latitude === null || a.longitude === null).length;

  return (
    <Card>
      <Stack gap="sm">
        <Group justify="space-between" wrap="wrap" gap="sm">
          <Chip.Group multiple value={layers} onChange={setLayers}>
            <Group gap="xs">
              <Chip value="hotels" color="tour" variant="light">
                Отели ({city.hotels.length})
              </Chip>
              <Chip value="attractions" color="tour" variant="light">
                Достопримечательности ({city.attractions.length})
              </Chip>
            </Group>
          </Chip.Group>
          {noCoords > 0 && (
            <Text fz="xs" c="dimmed">
              Без координат и не показаны на карте: {noCoords}
            </Text>
          )}
        </Group>
        <MapView
          markers={markers.length ? markers : [{ id: 'center', lat: city.latitude, lon: city.longitude, kind: 'city', label: city.name }]}
          height={460}
          legend={
            <>
              <LegendItem kind="hotel" label="Отель" />
              <LegendItem kind="attraction" label="Достопримечательность" />
            </>
          }
        />
      </Stack>
    </Card>
  );
}
