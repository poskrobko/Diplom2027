import { Card, Group, Stack, Text, Title } from '@mantine/core';
import { IconArrowRight, IconPlaneDeparture, IconWallet } from '@tabler/icons-react';
import { Link } from 'react-router';
import type { CityShort } from '../api/types';
import { formatHours, formatMoney } from '../utils/format';

/** Карточка города для каталога и главной. */
export function CityCard({ city }: { city: CityShort }) {
  return (
    <Card
      component={Link}
      to={`/catalog/cities/${city.id}`}
      style={{ textDecoration: 'none', color: 'inherit', display: 'flex', flexDirection: 'column' }}
      h="100%"
    >
      <Stack gap={6} style={{ flex: 1 }}>
        <Text fz="xs" fw={700} tt="uppercase" c="var(--c-primary-strong)" style={{ letterSpacing: '.06em' }}>
          {city.country.name}
        </Text>
        <Title order={3}>{city.name}</Title>
        <Text c="dimmed" fz="sm" lineClamp={3} style={{ flex: 1 }}>
          {city.description_short || 'Описание пока не добавлено.'}
        </Text>
        <Group gap="md" mt="sm" justify="space-between" wrap="nowrap">
          <Group gap="md" wrap="wrap">
            <Group gap={4} wrap="nowrap">
              <IconPlaneDeparture size={16} color="var(--c-ink-muted)" />
              <Text fz="sm">{formatHours(city.flight_hours)}</Text>
            </Group>
            <Group gap={4} wrap="nowrap">
              <IconWallet size={16} color="var(--c-ink-muted)" />
              <Text fz="sm">{formatMoney(city.avg_daily_cost_usd)} / день</Text>
            </Group>
          </Group>
          <IconArrowRight size={18} color="var(--c-primary-strong)" />
        </Group>
      </Stack>
    </Card>
  );
}
