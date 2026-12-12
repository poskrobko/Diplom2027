import type { ReactNode } from 'react';
import { Badge, Card, Group, Stack, Text, Title } from '@mantine/core';
import { IconClock, IconFlame, IconTicket } from '@tabler/icons-react';
import type { Attraction } from '../api/types';
import { formatDuration, formatMoney } from '../utils/format';

export function AttractionMeta({ a }: { a: Attraction }) {
  return (
    <Group gap="md">
      <Group gap={4}>
        <IconClock size={16} color="var(--c-ink-muted)" />
        <Text fz="sm">{formatDuration(a.visit_duration_min)}</Text>
      </Group>
      <Group gap={4}>
        <IconTicket size={16} color="var(--c-ink-muted)" />
        <Text fz="sm">{a.price_byn > 0 ? formatMoney(a.price_byn) : 'Бесплатно'}</Text>
      </Group>
      <Group gap={4}>
        <IconFlame size={16} color="var(--c-ink-muted)" />
        <Text fz="sm">Популярность {a.popularity}/10</Text>
      </Group>
    </Group>
  );
}

export function AttractionCard({ attraction, extra, children }: { attraction: Attraction; extra?: ReactNode; children?: ReactNode }) {
  return (
    <Card h="100%">
      <Stack gap="xs">
        <Group justify="space-between" align="flex-start" wrap="nowrap">
          <Stack gap={4} style={{ minWidth: 0 }}>
            <Badge variant="light" color="amber" tt="none" w="fit-content">
              {attraction.category.name}
            </Badge>
            <Title order={4}>{attraction.name}</Title>
          </Stack>
          {extra}
        </Group>
        <Text fz="sm" c="dimmed" lineClamp={4}>
          {attraction.description}
        </Text>
        <AttractionMeta a={attraction} />
        {children}
      </Stack>
    </Card>
  );
}
