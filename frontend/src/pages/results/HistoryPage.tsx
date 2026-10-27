import { useState } from 'react';
import { Badge, Box, Button, Card, Group, Pagination, Table, Text } from '@mantine/core';
import { IconAdjustmentsHorizontal, IconArrowRight, IconHistory, IconTrophy } from '@tabler/icons-react';
import { Link } from 'react-router';
import { useRuns } from '../../api/queries/recommendations';
import type { RunShort } from '../../api/types';
import { PageHeader } from '../../components/PageHeader';
import { EmptyState, ErrorState, LoadingState } from '../../components/states';
import { formatDateTime } from '../../utils/format';

function topCityName(top: RunShort['top_city']): string | null {
  if (!top) return null;
  if (typeof top === 'string') return top;
  return `${top.name}${top.country?.name ? ` (${top.country.name})` : ''}`;
}

export function HistoryPage() {
  const [page, setPage] = useState(1);
  const runs = useRuns(page);

  return (
    <>
      <PageHeader
        title="История подборов"
        subtitle="Каждый запуск сохраняется вместе со снимком предпочтений, поэтому результат можно открыть повторно."
        actions={
          <Button component={Link} to="/preferences" leftSection={<IconAdjustmentsHorizontal size={18} />}>
            Подобрать поездку
          </Button>
        }
      />
      {runs.isPending ? (
        <LoadingState variant="table" />
      ) : runs.isError ? (
        <ErrorState error={runs.error} onRetry={() => void runs.refetch()} />
      ) : runs.data.items.length === 0 ? (
        <EmptyState
          icon={<IconHistory size={34} />}
          title="Подборов пока не было"
          description="Заполните анкету предпочтений — система предложит направления и объяснит свой выбор."
          action={
            <Button component={Link} to="/preferences">
              Подобрать поездку
            </Button>
          }
        />
      ) : (
        <Card p={0}>
          <Box className="table-scroll">
            <Table highlightOnHover verticalSpacing="sm" horizontalSpacing="md" miw={640}>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>№</Table.Th>
                  <Table.Th>Дата</Table.Th>
                  <Table.Th>Профиль</Table.Th>
                  <Table.Th>Лучшее направление</Table.Th>
                  <Table.Th>Метод</Table.Th>
                  <Table.Th />
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {runs.data.items.map((r) => {
                  const top = topCityName(r.top_city);
                  return (
                    <Table.Tr key={r.run_id}>
                      <Table.Td fw={700}>{r.run_id}</Table.Td>
                      <Table.Td>{formatDateTime(r.created_at)}</Table.Td>
                      <Table.Td>{r.profile_name}</Table.Td>
                      <Table.Td>
                        {top ? (
                          <Group gap={6} wrap="nowrap">
                            <IconTrophy size={16} color="var(--c-amber)" />
                            <Text fz="sm" fw={600}>
                              {top}
                            </Text>
                          </Group>
                        ) : (
                          <Text fz="sm" c="dimmed">
                            нет подходящих
                          </Text>
                        )}
                      </Table.Td>
                      <Table.Td>
                        <Badge variant="light" color="tour" tt="uppercase">
                          {r.method}
                        </Badge>
                      </Table.Td>
                      <Table.Td ta="right">
                        <Button component={Link} to={`/results/${r.run_id}`} size="xs" variant="light" rightSection={<IconArrowRight size={14} />}>
                          Открыть
                        </Button>
                      </Table.Td>
                    </Table.Tr>
                  );
                })}
              </Table.Tbody>
            </Table>
          </Box>
          {runs.data.total > runs.data.page_size && (
            <Group justify="center" p="md">
              <Pagination total={Math.ceil(runs.data.total / runs.data.page_size)} value={page} onChange={setPage} />
            </Group>
          )}
        </Card>
      )}
    </>
  );
}
