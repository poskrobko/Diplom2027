import { Group, Stack, Title } from '@mantine/core';
import { IconRoute } from '@tabler/icons-react';
import type { SelectionDiploma } from '../../api/types';
import { normalizeRoute } from './normalize';
import { RouteView } from './RouteView';

/** Маршрут по дням в карточке подборки (флаг route); без маршрута ничего не показывает. */
export function SelectionRoute({ selection }: { selection: SelectionDiploma }) {
  const plan = normalizeRoute(
    selection.route,
    selection.attractions.map((a) => a.attraction),
  );
  if (!plan || plan.days.length === 0) return null;
  const start =
    plan.start ??
    (selection.hotel && selection.hotel.latitude !== null && selection.hotel.longitude !== null
      ? { lat: selection.hotel.latitude, lon: selection.hotel.longitude, name: selection.hotel.name }
      : null);
  return (
    <Stack gap="md">
      <Group gap="sm">
        <IconRoute size={24} color="var(--c-primary-strong)" />
        <Title order={2}>Маршрут по дням</Title>
      </Group>
      <RouteView plan={{ ...plan, start }} hotelName={selection.hotel?.name} />
    </Stack>
  );
}
