import { useState } from 'react';
import { Badge, Box, Button, Card, Drawer, Group, Progress, SimpleGrid, Stack, Switch, Table, Text, Title } from '@mantine/core';
import { IconChecklist, IconCircleCheck, IconPencil } from '@tabler/icons-react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../api/client';
import type { CompletenessCity, CompletenessReport } from '../../api/types';
import { completenessRows, percentColor } from './rows';
import { EmptyState, ErrorState, LoadingState } from '../../components/states';
import { CityEditor } from '../../pages/kb/CityEditor';

/** Вкладка «Полнота» базы знаний (флаг kb_completeness). */
export function CompletenessTab() {
  const q = useQuery({ queryKey: ['kb', 'completeness'], queryFn: () => api.get<CompletenessReport | CompletenessCity[]>('/kb/completeness') });
  const [onlyIssues, setOnlyIssues] = useState(true);
  const [editing, setEditing] = useState<number | null>(null);

  if (q.isPending) return <LoadingState variant="table" />;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => void q.refetch()} />;
  const rows = completenessRows(q.data).sort((a, b) => a.percent - b.percent || a.name.localeCompare(b.name, 'ru'));
  const shown = onlyIssues ? rows.filter((r) => r.issues.length > 0) : rows;
  const avg = rows.length ? Math.round(rows.reduce((s, r) => s + r.percent, 0) / rows.length) : 0;
  const complete = rows.filter((r) => r.issues.length === 0).length;
  const issues = rows.reduce((s, r) => s + r.issues.length, 0);

  return (
    <Stack gap="lg">
      <Group gap="sm">
        <IconChecklist size={22} color="var(--c-primary-strong)" />
        <Title order={3}>Контроль полноты базы знаний</Title>
      </Group>
      <Text fz="sm" c="dimmed">
        Проверяется: климат за 12 месяцев, все экспертные оценки, не меньше 3 отелей и 8 достопримечательностей, координаты у
        всех объектов, часы работы у музеев, актуальные смысловые векторы, описание города не короче 100 символов.
      </Text>
      <SimpleGrid cols={{ base: 1, sm: 3 }} spacing="md">
        <Card withBorder shadow="none" padding="md">
          <Text fz="xs" c="dimmed" fw={600}>
            Средняя полнота
          </Text>
          <Group gap="sm" align="center" wrap="nowrap">
            <Text fz={28} fw={800} ff="var(--font-heading)">
              {avg} %
            </Text>
            <Progress value={avg} color={percentColor(avg)} style={{ flex: 1 }} radius="xl" size="lg" aria-hidden />
          </Group>
        </Card>
        <Card withBorder shadow="none" padding="md">
          <Text fz="xs" c="dimmed" fw={600}>
            Города без замечаний
          </Text>
          <Text fz={28} fw={800} ff="var(--font-heading)">
            {complete} из {rows.length}
          </Text>
        </Card>
        <Card withBorder shadow="none" padding="md">
          <Text fz="xs" c="dimmed" fw={600}>
            Замечаний всего
          </Text>
          <Text fz={28} fw={800} ff="var(--font-heading)" c={issues ? 'var(--c-danger)' : 'var(--c-success)'}>
            {issues}
          </Text>
        </Card>
      </SimpleGrid>
      <Switch color="tour" label="Только города с замечаниями" checked={onlyIssues} onChange={(e) => setOnlyIssues(e.currentTarget.checked)} />
      {shown.length === 0 ? (
        <EmptyState icon={<IconCircleCheck size={34} />} title="Замечаний нет" description="Все города заполнены полностью." />
      ) : (
        <Box className="table-scroll">
          <Table striped verticalSpacing="sm" miw={760} aria-label="Полнота данных по городам">
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Город</Table.Th>
                <Table.Th w={200}>Полнота</Table.Th>
                <Table.Th>Что заполнить</Table.Th>
                <Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {shown.map((r) => (
                <Table.Tr key={r.id ?? r.name}>
                  <Table.Td>
                    <Text fw={700}>{r.name}</Text>
                    {r.country && (
                      <Text fz="xs" c="dimmed">
                        {r.country}
                      </Text>
                    )}
                  </Table.Td>
                  <Table.Td>
                    <Group gap="sm" wrap="nowrap">
                      <Progress value={r.percent} color={percentColor(r.percent)} style={{ flex: 1 }} radius="xl" size="md" aria-hidden />
                      <Text fz="sm" fw={700} w={44} ta="right">
                        {r.percent} %
                      </Text>
                    </Group>
                  </Table.Td>
                  <Table.Td>
                    {r.issues.length === 0 ? (
                      <Badge color="green" variant="light" tt="none" leftSection={<IconCircleCheck size={12} />}>
                        Всё заполнено
                      </Badge>
                    ) : (
                      <Stack gap={4}>
                        {r.issues.map((i) => (
                          <Text key={i.code + i.text} fz="sm">
                            • {i.text}
                          </Text>
                        ))}
                      </Stack>
                    )}
                  </Table.Td>
                  <Table.Td>
                    {r.id !== null && (
                      <Button size="xs" variant="light" leftSection={<IconPencil size={14} />} onClick={() => setEditing(r.id)}>
                        Исправить
                      </Button>
                    )}
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Box>
      )}
      <Drawer opened={editing !== null} onClose={() => { setEditing(null); void q.refetch(); }} position="right" size="xl" title={<Text fw={700}>Редактирование города</Text>}>
        {editing !== null && <CityEditor key={editing} id={editing} onCreated={() => undefined} />}
      </Drawer>
    </Stack>
  );
}
