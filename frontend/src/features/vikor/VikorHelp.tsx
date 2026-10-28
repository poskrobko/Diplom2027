import { Accordion, List, Text } from '@mantine/core';
import { IconHelpCircle } from '@tabler/icons-react';

/** Справка «Как работает VIKOR» простым языком. */
export function VikorHelp() {
  return (
    <Accordion variant="contained" radius="lg" chevronPosition="right">
      <Accordion.Item value="vikor">
        <Accordion.Control icon={<IconHelpCircle size={20} color="var(--c-primary-strong)" />}>
          <Text fw={700}>Как работает VIKOR (поиск компромисса)</Text>
        </Accordion.Control>
        <Accordion.Panel>
          <Text mb="sm">
            VIKOR ищет <b>компромиссный</b> вариант: хороший в целом и без сильных провалов хотя бы по одному важному критерию.
          </Text>
          <List type="ordered" spacing={6} mb="sm">
            <List.Item>По каждому критерию определяется, насколько город отстаёт от лучшего значения (с учётом важности).</List.Item>
            <List.Item>
              Считаются две величины: <b>S</b> — суммарное отставание по всем критериям («общая польза») и <b>R</b> — самое
              большое отставание по одному критерию («худший провал»).
            </List.Item>
            <List.Item>
              Из них складывается итоговая оценка <b>Q</b> (поровну S и R). Чем Q меньше, тем лучше; балл в интерфейсе = 1 − Q.
            </List.Item>
            <List.Item>
              Затем проверяются два условия компромисса: лидер должен заметно опережать второй вариант и быть лучшим по S или R.
              Если условие не выполнено, VIKOR честно говорит: «равноценны несколько вариантов».
            </List.Item>
          </List>
        </Accordion.Panel>
      </Accordion.Item>
    </Accordion>
  );
}
