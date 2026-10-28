import { Alert, Card, Group, Stack, Text, ThemeIcon, Title } from '@mantine/core';
import { IconCircleCheck, IconCircleX, IconScale } from '@tabler/icons-react';
import type { VikorInfo } from '../../api/types';
import { formatNumber } from '../../utils/format';

function Condition({ ok, title, text }: { ok: boolean; title: string; text: string }) {
  return (
    <Group gap="sm" wrap="nowrap" align="flex-start">
      <ThemeIcon color={ok ? 'green' : 'red'} variant="light" radius="xl" style={{ flexShrink: 0 }}>
        {ok ? <IconCircleCheck size={18} /> : <IconCircleX size={18} />}
      </ThemeIcon>
      <Stack gap={0}>
        <Text fw={700} fz="sm">
          {title}: {ok ? 'выполнено' : 'не выполнено'}
        </Text>
        <Text fz="sm" c="dimmed">
          {text}
        </Text>
      </Stack>
    </Group>
  );
}

/** Условия компромисса VIKOR (C1, C2) и компромиссное множество — словами. */
export function VikorConditions({ vikor, nameOf }: { vikor: VikorInfo; nameOf: (id: number) => string }) {
  const dq = vikor.dq ?? null;
  const set = vikor.compromise_set ?? [];
  const both = vikor.c1 && vikor.c2;
  return (
    <Card>
      <Stack gap="md">
        <Group gap="sm">
          <IconScale size={22} color="var(--c-primary-strong)" />
          <Title order={2} fz={22}>
            Условия компромисса VIKOR
          </Title>
        </Group>
        <Condition
          ok={vikor.c1}
          title="Заметное преимущество (C1)"
          text={`Лидер опережает второй вариант по оценке Q не меньше чем на порог${dq !== null ? ` DQ = ${formatNumber(dq, 2)}` : ''}. Порог зависит от числа городов: чем их больше, тем он меньше.`}
        />
        <Condition
          ok={vikor.c2}
          title="Устойчивость лидера (C2)"
          text="Лидер по Q также лучший либо по суммарному отставанию от идеала (S), либо по самому большому отставанию (R)."
        />
        {set.length > 0 && (
          <Alert color={both ? 'green' : 'amber'} variant="light" title={both ? 'Компромиссное решение найдено' : 'Несколько равноценных вариантов'}>
            {both
              ? `${nameOf(set[0])} — лучший компромисс: хорош в целом и без сильных провалов.`
              : `Компромиссное множество: ${set.map(nameOf).join(', ')}. По методу VIKOR эти города можно считать равноценными — выбирайте по личным предпочтениям.`}
          </Alert>
        )}
      </Stack>
    </Card>
  );
}
