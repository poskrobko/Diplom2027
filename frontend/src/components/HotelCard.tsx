import type { ReactNode } from 'react';
import { Badge, Card, Group, Stack, Text, Title, Tooltip } from '@mantine/core';
import { IconInfoCircle, IconMapPin, IconMoon } from '@tabler/icons-react';
import type { Hotel } from '../api/types';
import { formatKm, formatMoney } from '../utils/format';
import { GuestRating, Stars } from './badges';

export function AmenityList({ amenities, highlight }: { amenities: Hotel['amenities']; highlight?: string[] }) {
  if (!amenities.length) return <Text fz="sm" c="dimmed">Удобства не указаны</Text>;
  return (
    <Group gap={6}>
      {amenities.map((a) => {
        const wanted = highlight?.includes(a.code);
        return (
          <Badge key={a.code} variant={wanted ? 'light' : 'default'} color={wanted ? 'tour' : 'gray'} tt="none" fw={600}>
            {a.name}
          </Badge>
        );
      })}
    </Group>
  );
}

/** Карточка отеля; extra — правая часть (балл, выбор), footer — разложение балла. */
export function HotelCard({ hotel, extra, footer, highlightAmenities, className }: {
  hotel: Hotel;
  extra?: ReactNode;
  footer?: ReactNode;
  highlightAmenities?: string[];
  className?: string;
}) {
  return (
    <Card className={className}>
      <Stack gap="sm">
        <Group justify="space-between" align="flex-start" wrap="nowrap" gap="md">
          <Stack gap={6} style={{ flex: 1, minWidth: 0 }}>
            <Group gap="xs">
              <Title order={3}>{hotel.name}</Title>
              {hotel.is_demo && (
                <Tooltip label="Отель из демонстрационного набора данных: цены и характеристики условные" withArrow multiline w={260}>
                  <Badge variant="outline" color="ink" tt="none" leftSection={<IconInfoCircle size={12} />}>
                    Демо-данные
                  </Badge>
                </Tooltip>
              )}
            </Group>
            <Group gap="md">
              <Stars value={hotel.stars} />
              <GuestRating value={hotel.rating} />
            </Group>
          </Stack>
          {extra}
        </Group>
        <Group gap="lg">
          <Group gap={4}>
            <IconMoon size={16} color="var(--c-ink-muted)" />
            <Text fz="sm" fw={700}>
              {formatMoney(hotel.price_per_night_usd)}
            </Text>
            <Text fz="sm" c="dimmed">
              за ночь (номер)
            </Text>
          </Group>
          <Group gap={4}>
            <IconMapPin size={16} color="var(--c-ink-muted)" />
            <Text fz="sm">{formatKm(hotel.distance_center_km)} до центра</Text>
          </Group>
        </Group>
        {hotel.description && (
          <Text fz="sm" c="dimmed" lineClamp={3}>
            {hotel.description}
          </Text>
        )}
        <AmenityList amenities={hotel.amenities} highlight={highlightAmenities} />
        {footer}
      </Stack>
    </Card>
  );
}
