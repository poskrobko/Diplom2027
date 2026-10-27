import { Badge, Group, Text, Tooltip } from '@mantine/core';
import { IconCircleCheck, IconClockHour4, IconFileCertificate, IconEPassport, IconStarFilled, IconStar } from '@tabler/icons-react';
import type { VisaRegime } from '../api/types';
import { visaName } from '../data/reference';
import { formatNumber, scoreToPercent } from '../utils/format';

const VISA_STYLE: Record<VisaRegime, { color: string; icon: typeof IconEPassport }> = {
  none: { color: 'green', icon: IconCircleCheck },
  on_arrival: { color: 'amber', icon: IconClockHour4 },
  evisa: { color: 'tour', icon: IconFileCertificate },
  required: { color: 'red', icon: IconEPassport },
};

/** Визовый режим для граждан Беларуси — цвет дублируется иконкой и текстом. */
export function VisaBadge({ regime, label }: { regime: VisaRegime; label?: string }) {
  const style = VISA_STYLE[regime] ?? VISA_STYLE.required;
  const Icon = style.icon;
  return (
    <Tooltip label="Визовый режим для граждан Республики Беларусь" withArrow>
      <Badge color={style.color} variant="light" leftSection={<Icon size={14} />} tt="none" fw={700}>
        {label || visaName(regime)}
      </Badge>
    </Tooltip>
  );
}

/** Звёздность отеля. */
export function Stars({ value, size = 16 }: { value: number; size?: number }) {
  return (
    <Group gap={2} wrap="nowrap" aria-label={`${value} из 5 звёзд`} role="img">
      {Array.from({ length: 5 }, (_, i) =>
        i < value ? (
          <IconStarFilled key={i} size={size} color="var(--c-amber)" />
        ) : (
          <IconStar key={i} size={size} color="var(--c-border)" />
        ),
      )}
    </Group>
  );
}

/** Рейтинг гостей 0–10. */
export function GuestRating({ value }: { value: number }) {
  return (
    <Badge color="amber" variant="filled" tt="none" fw={700} radius="sm">
      {formatNumber(value, 1)} / 10
    </Badge>
  );
}

/** Балл соответствия 0–100 крупным шрифтом. */
export function ScoreValue({ score, size = 'md' }: { score: number; size?: 'sm' | 'md' | 'lg' }) {
  const fz = size === 'lg' ? 36 : size === 'sm' ? 20 : 28;
  return (
    <Group gap={4} align="baseline" wrap="nowrap">
      <span className="score-big" style={{ fontSize: fz }}>
        {scoreToPercent(score)}
      </span>
      <Text c="dimmed" fz="sm" fw={600}>
        из 100
      </Text>
    </Group>
  );
}
