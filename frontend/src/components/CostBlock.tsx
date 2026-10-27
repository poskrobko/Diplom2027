import { Card, Divider, Group, Stack, Text, Title } from '@mantine/core';
import { IconBed, IconCalculator, IconPlaneDeparture, IconToolsKitchen2 } from '@tabler/icons-react';
import type { EstimatedCost } from '../api/types';
import { formatMoney } from '../utils/format';

/** Оценка стоимости поездки: перелёт, проживание, расходы на месте. */
export function CostBlock({ cost, title = 'Оценка стоимости поездки' }: { cost: EstimatedCost; title?: string }) {
  const rows = [
    { icon: IconPlaneDeparture, label: 'Перелёт туда-обратно', value: cost.flight },
    { icon: IconBed, label: 'Проживание', value: cost.lodging },
    { icon: IconToolsKitchen2, label: 'Питание, транспорт, развлечения', value: cost.daily },
  ];
  return (
    <Card>
      <Group gap="sm" mb="sm">
        <IconCalculator size={22} color="var(--c-primary-strong)" />
        <Title order={3}>{title}</Title>
      </Group>
      <Stack gap="xs">
        {rows.map((r) => (
          <Group key={r.label} justify="space-between" wrap="nowrap">
            <Group gap={8} wrap="nowrap">
              <r.icon size={18} color="var(--c-ink-muted)" />
              <Text fz="sm">{r.label}</Text>
            </Group>
            <Text fw={700} style={{ whiteSpace: 'nowrap' }}>
              {formatMoney(r.value)}
            </Text>
          </Group>
        ))}
        <Divider />
        <Group justify="space-between">
          <Text fw={700}>Итого на группу</Text>
          <Text className="score-big" fz={24}>
            {formatMoney(cost.total)}
          </Text>
        </Group>
        <Text fz="xs" c="dimmed">
          Оценочная стоимость по справочным данным, не является предложением тура.
        </Text>
      </Stack>
    </Card>
  );
}

