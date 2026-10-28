import { Box, Group, Text, Tooltip, UnstyledButton } from '@mantine/core';
import { formatSaaty, intensityOf, saatyPhrase, SAATY_SCALE, SEGMENT_LABELS, toSaaty } from './saaty';

const LEFT = '#FE5D26';
const RIGHT = '#FAA300';
const CENTER = '#6B5646';

/** Шкала Саати из 17 сегментов: слева — «левый важнее», в центре — «равны», справа — «правый важнее».
 *  Высота сегмента растёт к краям, выбранный и «заполненные» до центра сегменты закрашены. */
export function SaatyScale({
  value,
  onChange,
  left,
  right,
  disabled,
}: {
  value: number;
  onChange: (v: number) => void;
  left: string;
  right: string;
  disabled?: boolean;
}) {
  const current = toSaaty(value);
  const currentIndex = SAATY_SCALE.findIndex((v) => Math.abs(v - current) < 1e-9);
  const center = 8;

  return (
    <Box>
      <Group gap={3} wrap="nowrap" align="flex-end" role="radiogroup" aria-label={`Что важнее: «${left}» или «${right}»`} h={44}>
        {SAATY_SCALE.map((v, i) => {
          const k = intensityOf(v);
          const selected = i === currentIndex;
          const filled = currentIndex < center ? i >= currentIndex && i < center : currentIndex > center ? i <= currentIndex && i > center : false;
          const color = i < center ? LEFT : i > center ? RIGHT : CENTER;
          const height = 14 + (k - 1) * 3.6;
          const phrase = saatyPhrase(v, left, right);
          return (
            <Tooltip key={i} label={`${phrase} (${formatSaaty(v)})`} withArrow openDelay={250} multiline maw={260}>
              <UnstyledButton
                role="radio"
                aria-checked={selected}
                aria-label={phrase}
                disabled={disabled}
                onClick={() => onChange(v)}
                style={{
                  flex: 1,
                  minWidth: 12,
                  height,
                  borderRadius: 6,
                  border: `2px solid ${selected ? '#2E1F14' : color}`,
                  background: selected ? color : filled ? `${color}66` : '#FFFFFF',
                  opacity: disabled ? 0.5 : 1,
                  transition: 'background-color 120ms, transform 120ms',
                  transform: selected ? 'scaleY(1.06)' : undefined,
                }}
              />
            </Tooltip>
          );
        })}
      </Group>
      {/* Подписи основных градаций — на широких экранах; на узких достаточно фразы под шкалой. */}
      {/* Две строки подписей, чтобы соседние («умеренно» и «немного») не наезжали друг на друга. */}
      <Box visibleFrom="sm" mt={4} style={{ display: 'grid', gridTemplateColumns: 'repeat(17, minmax(0, 1fr))', columnGap: 3, rowGap: 0 }}>
        {SAATY_SCALE.map((v, i) => {
          const k = intensityOf(v);
          const label = SEGMENT_LABELS[k];
          if (!label) return null;
          return (
            <Text
              key={i}
              fz={11}
              c={i === currentIndex ? 'var(--c-ink)' : 'dimmed'}
              fw={i === currentIndex ? 800 : 600}
              ta="center"
              style={{ gridColumn: i + 1, gridRow: k === 7 || k === 2 ? 2 : 1, whiteSpace: 'nowrap', lineHeight: 1.25, justifySelf: 'center' }}
            >
              {label}
            </Text>
          );
        })}
      </Box>
      <Group justify="space-between" mt={2} gap="xs" wrap="nowrap">
        <Text fz="xs" c="var(--c-primary-strong)" fw={700}>
          ← важнее «{left}»
        </Text>
        <Text fz="xs" c="#7A4E00" fw={700} ta="right">
          важнее «{right}» →
        </Text>
      </Group>
    </Box>
  );
}
