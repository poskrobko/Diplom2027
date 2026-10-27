import { Accordion, List, Text } from '@mantine/core';
import { IconHelpCircle } from '@tabler/icons-react';

/** Справка «Как работает TOPSIS» простым языком. */
export function TopsisHelp() {
  return (
    <Accordion variant="contained" radius="lg" chevronPosition="right">
      <Accordion.Item value="topsis">
        <Accordion.Control icon={<IconHelpCircle size={20} color="var(--c-primary-strong)" />}>
          <Text fw={700}>Как работает TOPSIS</Text>
        </Accordion.Control>
        <Accordion.Panel>
          <Text mb="sm">
            TOPSIS — метод многокритериального выбора. Он ищет вариант, который <b>ближе всего к идеалу</b> и одновременно{' '}
            <b>дальше всего от худшего варианта</b>.
          </Text>
          <List type="ordered" spacing={6} mb="sm">
            <List.Item>
              Сначала отсеиваются города, не подходящие по жёстким ограничениям: виза, бюджет, длительность перелёта, климатические
              данные, звёздность отелей.
            </List.Item>
            <List.Item>
              Значения критериев приводятся к единой шкале, чтобы доллары, часы и баллы можно было сравнивать между собой.
            </List.Item>
            <List.Item>Каждый критерий умножается на важность, которую вы указали в анкете (0–5).</List.Item>
            <List.Item>
              Из лучших значений по каждому критерию составляется «идеальный» город, из худших — «антиидеальный». Для стоимости
              и времени перелёта лучшим считается меньшее значение.
            </List.Item>
            <List.Item>
              Для каждого города считается, насколько он близок к идеалу по сравнению с антиидеалом. Это и есть балл: 100 —
              совпадение с идеалом, 0 — совпадение с худшим вариантом.
            </List.Item>
          </List>
          <Text fz="sm" c="dimmed">
            Диаграмма вкладов показывает, какие критерии сильнее всего повлияли на оценку города. Сильные стороны — критерии,
            по которым город заметно лучше среднего среди кандидатов, слабые — заметно хуже.
          </Text>
        </Accordion.Panel>
      </Accordion.Item>
    </Accordion>
  );
}
