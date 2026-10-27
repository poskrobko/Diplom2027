import { Badge, Button, Group, Stack, Text, Tooltip } from '@mantine/core';
import { IconSparkles } from '@tabler/icons-react';
import { WEIGHT_LABELS } from '../data/criteria';

/** Важность критерия 0–5: шесть кнопок с подписью текущего значения. */
export function WeightInput({
  value,
  onChange,
  label,
  description,
  fromText,
}: {
  value: number;
  onChange: (v: number) => void;
  label: string;
  description?: string;
  fromText?: boolean;
}) {
  const id = `w-${label.replace(/\s+/g, '-')}`;
  return (
    <Group justify="space-between" align="center" gap="md" wrap="wrap" py="sm" style={{ borderBottom: '1px solid var(--c-border)' }}>
      <Stack gap={2} style={{ flex: '1 1 260px', minWidth: 0 }}>
        <Group gap={8}>
          <Text fw={700} id={id}>
            {label}
          </Text>
          {fromText && (
            <Badge size="sm" variant="light" color="tour" tt="none" leftSection={<IconSparkles size={12} />}>
              из описания
            </Badge>
          )}
        </Group>
        {description && (
          <Text fz="sm" c="dimmed">
            {description}
          </Text>
        )}
      </Stack>
      <Stack gap={4} align="flex-end" style={{ flex: '0 0 auto' }}>
        <Group gap={4} role="radiogroup" aria-labelledby={id} wrap="nowrap">
          {[0, 1, 2, 3, 4, 5].map((v) => (
            <Tooltip key={v} label={WEIGHT_LABELS[v]} withArrow openDelay={300}>
              <Button
                size="compact-md"
                w={40}
                h={36}
                px={0}
                role="radio"
                aria-checked={value === v}
                aria-label={`${v} — ${WEIGHT_LABELS[v]}`}
                variant={value === v ? 'filled' : 'default'}
                color="tour"
                onClick={() => onChange(v)}
              >
                {v}
              </Button>
            </Tooltip>
          ))}
        </Group>
        <Text fz="xs" fw={700} c={value === 0 ? 'dimmed' : 'var(--c-primary-strong)'}>
          {WEIGHT_LABELS[value] ?? ''}
        </Text>
      </Stack>
    </Group>
  );
}
