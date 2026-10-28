import { Accordion, List, Text } from '@mantine/core';
import { IconHelpCircle } from '@tabler/icons-react';

/** Справка «Как работает SAW» простым языком. */
export function SawHelp() {
  return (
    <Accordion variant="contained" radius="lg" chevronPosition="right">
      <Accordion.Item value="saw">
        <Accordion.Control icon={<IconHelpCircle size={20} color="var(--c-primary-strong)" />}>
          <Text fw={700}>Как работает SAW (взвешенная сумма)</Text>
        </Accordion.Control>
        <Accordion.Panel>
          <Text mb="sm">
            SAW — самый наглядный метод: он работает как школьный средний балл с «коэффициентами важности».
          </Text>
          <List type="ordered" spacing={6} mb="sm">
            <List.Item>
              Каждое значение делится на лучшее среди городов: лучший город по критерию получает 1, остальные — долю от него. Для
              стоимости и перелёта лучшим считается меньшее значение.
            </List.Item>
            <List.Item>Эти доли умножаются на важность критерия, которую вы указали.</List.Item>
            <List.Item>Произведения складываются — получается балл города. Чем он больше, тем выше место.</List.Item>
          </List>
          <Text fz="sm" c="dimmed">
            Особенность: сильная сторона города может «перекрыть» слабую. Поэтому результаты SAW сравнивают с TOPSIS и VIKOR —
            если все методы согласны, рекомендация надёжна.
          </Text>
        </Accordion.Panel>
      </Accordion.Item>
    </Accordion>
  );
}
