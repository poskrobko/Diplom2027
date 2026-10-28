import { useState, type ReactNode } from 'react';
import { Affix, Box, Button, Card, Checkbox, Group, Text, Transition } from '@mantine/core';
import { IconScale, IconX } from '@tabler/icons-react';
import { Link } from 'react-router';
import { useAppConfig } from '../../config/ConfigContext';

export const COMPARE_MAX = 3;

/** Выбор 2–3 подборок для сравнения в «Мои подборки» (флаг selection_compare).
 *  При выключенном флаге карточки и страница не меняются. */
export function useCompareSelection() {
  const { isEnabled } = useAppConfig();
  const enabled = isEnabled('selection_compare');
  const [selected, setSelected] = useState<number[]>([]);

  const toggle = (id: number) =>
    setSelected((s) => (s.includes(id) ? s.filter((x) => x !== id) : s.length >= COMPARE_MAX ? s : [...s, id]));

  const wrap = (id: number, card: ReactNode): ReactNode => {
    if (!enabled) return card;
    const on = selected.includes(id);
    const full = !on && selected.length >= COMPARE_MAX;
    return (
      <Box pos="relative" key={id} h="100%">
        {card}
        <Box
          pos="absolute"
          bottom={14}
          right={48}
          px={8}
          py={4}
          style={{ background: on ? 'var(--c-sun)' : 'rgba(255, 251, 242, .95)', border: '1px solid var(--c-border)', borderRadius: 999 }}
        >
          <Checkbox
            size="xs"
            color="tour"
            checked={on}
            disabled={full}
            onChange={() => toggle(id)}
            label={<Text fz="xs" fw={700}>Сравнить</Text>}
            aria-label="Выбрать для сравнения"
          />
        </Box>
      </Box>
    );
  };

  const bar: ReactNode = enabled ? (
    <Affix position={{ bottom: 20, left: 0, right: 0 }} zIndex={150}>
      <Transition mounted={selected.length > 0} transition="slide-up">
        {(styles) => (
          <Group justify="center" style={styles} px="md">
            <Card shadow="lg" padding="sm" withBorder>
              <Group gap="sm" wrap="wrap" justify="center">
                <IconScale size={20} color="var(--c-primary-strong)" />
                <Text fw={700} fz="sm">
                  Выбрано для сравнения: {selected.length} из {COMPARE_MAX}
                </Text>
                {selected.length < 2 && (
                  <Text fz="sm" c="dimmed">
                    отметьте ещё хотя бы одну
                  </Text>
                )}
                <Button
                  component={Link}
                  to={`/selections/compare?ids=${selected.join(',')}`}
                  disabled={selected.length < 2}
                  leftSection={<IconScale size={16} />}
                  size="sm"
                  onClick={(e: React.MouseEvent) => {
                    if (selected.length < 2) e.preventDefault();
                  }}
                >
                  Сравнить
                </Button>
                <Button variant="subtle" size="sm" leftSection={<IconX size={16} />} onClick={() => setSelected([])}>
                  Сбросить
                </Button>
              </Group>
            </Card>
          </Group>
        )}
      </Transition>
    </Affix>
  ) : null;

  const hint: ReactNode = enabled ? (
    <Text fz="sm" c="dimmed">
      Отметьте «Сравнить» у двух-трёх подборок, чтобы сравнить их по критериям.
    </Text>
  ) : null;

  return { enabled, selected, wrap, bar, hint };
}
