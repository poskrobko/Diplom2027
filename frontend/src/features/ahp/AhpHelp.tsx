import { Accordion, List, Text } from '@mantine/core';
import { IconHelpCircle } from '@tabler/icons-react';

/** Справка «Что такое метод анализа иерархий» простым языком. */
export function AhpHelp() {
  return (
    <Accordion variant="contained" radius="lg" chevronPosition="right">
      <Accordion.Item value="ahp">
        <Accordion.Control icon={<IconHelpCircle size={20} color="var(--c-primary-strong)" />}>
          <Text fw={700}>Что такое метод анализа иерархий (МАИ)</Text>
        </Accordion.Control>
        <Accordion.Panel>
          <Text mb="sm">
            Иногда трудно сразу сказать, что пляж важен «на 4», а культура «на 3». Гораздо проще ответить на вопрос: «Что для
            меня важнее — пляж или культура, и насколько?». Метод анализа иерархий (автор — Томас Саати) превращает такие
            ответы в точные веса критериев.
          </Text>
          <List type="ordered" spacing={6} mb="sm">
            <List.Item>Сначала вы сравниваете попарно четыре группы: стоимость и дорогу, климат, впечатления, комфорт.</List.Item>
            <List.Item>Затем — критерии внутри каждой группы (например, культуру и природу внутри «Впечатлений»).</List.Item>
            <List.Item>
              Из ответов вычисляются веса: вес критерия = вес группы × вес критерия внутри группы. Итог показан диаграммой.
            </List.Item>
            <List.Item>
              Система проверяет, не противоречат ли ответы друг другу — это индекс согласованности (CR). Если CR больше 10 %,
              она подскажет, какую пару лучше пересмотреть, и предложит значение.
            </List.Item>
          </List>
          <Text fz="sm" c="dimmed">
            Пример противоречия: «стоимость важнее климата», «климат важнее впечатлений», но «впечатления важнее стоимости». Для
            двух элементов противоречий быть не может, поэтому для таких пар CR всегда равен нулю.
          </Text>
        </Accordion.Panel>
      </Accordion.Item>
    </Accordion>
  );
}
