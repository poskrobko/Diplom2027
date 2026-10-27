import { useState } from 'react';
import { Badge, Box, Card, Group, Pagination, Select, SimpleGrid, Stack, Table, Text, Tooltip } from '@mantine/core';
import { IconAlertTriangle, IconCircleCheck, IconClock, IconDatabase, IconLifebuoy } from '@tabler/icons-react';
import { useAiLog, useAiLogStats } from '../../api/queries/admin';
import type { AiLogEntry, AiLogStats } from '../../api/types';
import { EmptyState, ErrorState, LoadingState } from '../../components/states';
import { formatDateTime, formatNumber } from '../../utils/format';

const OPERATION_LABELS: Record<string, string> = {
  rank: 'Ранжирование (TOPSIS)',
  interest_match: 'Соответствие интересам',
  attraction_match: 'Подбор достопримечательностей',
  parse_profile: 'Разбор текста в профиль',
  embed: 'Построение векторов',
};

const STATUS: Record<AiLogEntry['status'], { label: string; color: string; icon: typeof IconCircleCheck }> = {
  ok: { label: 'Успешно', color: 'green', icon: IconCircleCheck },
  fallback: { label: 'Резервный режим', color: 'amber', icon: IconLifebuoy },
  error: { label: 'Ошибка', color: 'red', icon: IconAlertTriangle },
};

function Stat({ label, value, icon: Icon, color }: { label: string; value: string; icon: typeof IconClock; color: string }) {
  return (
    <Card withBorder shadow="none" padding="md">
      <Group gap="sm" wrap="nowrap">
        <Icon size={26} color={color} />
        <Stack gap={0}>
          <Text fz="xs" c="dimmed" fw={600}>
            {label}
          </Text>
          <Text className="score-big" fz={22}>
            {value}
          </Text>
        </Stack>
      </Group>
    </Card>
  );
}

function opCount(v: AiLogStats['by_operation'][string]): string {
  if (typeof v === 'number') return String(v);
  return String(v?.total ?? 0);
}

function StatsBlock() {
  const stats = useAiLogStats();
  if (stats.isPending) return <LoadingState variant="table" count={2} />;
  if (stats.isError) return <ErrorState error={stats.error} onRetry={() => void stats.refetch()} title="Сводка недоступна" />;
  const s = stats.data;
  const ops = Object.entries(s.by_operation ?? {});
  return (
    <Stack gap="sm">
      <Text fw={700}>Сводка за 7 дней</Text>
      <SimpleGrid cols={{ base: 2, md: 5 }} spacing="sm">
        <Stat label="Всего вызовов" value={String(s.total)} icon={IconDatabase} color="var(--c-ink-muted)" />
        <Stat label="Успешно" value={String(s.ok)} icon={IconCircleCheck} color="var(--c-success)" />
        <Stat label="Резервный режим" value={String(s.fallback)} icon={IconLifebuoy} color="var(--c-amber)" />
        <Stat label="Ошибки" value={String(s.error)} icon={IconAlertTriangle} color="var(--c-danger)" />
        <Stat label="Среднее время" value={s.avg_latency_ms !== null ? `${formatNumber(s.avg_latency_ms, 0)} мс` : '—'} icon={IconClock} color="var(--c-primary-strong)" />
      </SimpleGrid>
      {ops.length > 0 && (
        <Group gap="xs">
          {ops.map(([op, v]) => (
            <Badge key={op} variant="default" tt="none" size="lg">
              {OPERATION_LABELS[op] ?? op}: {opCount(v)}
            </Badge>
          ))}
        </Group>
      )}
    </Stack>
  );
}

export function AiLogTab() {
  const [operation, setOperation] = useState<string | null>(null);
  const [status, setStatus] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const log = useAiLog({ operation: operation ?? undefined, status: status ?? undefined, page });

  return (
    <Stack gap="lg">
      <StatsBlock />
      <Text fz="sm" c="dimmed">
        Журнал содержит только метаданные вызовов интеллектуального сервиса — тексты пользователей не сохраняются.
      </Text>
      <Group gap="sm">
        <Select
          placeholder="Все операции"
          aria-label="Фильтр по операции"
          data={Object.entries(OPERATION_LABELS).map(([value, label]) => ({ value, label }))}
          value={operation}
          onChange={(v) => {
            setPage(1);
            setOperation(v);
          }}
          clearable
          w={260}
        />
        <Select
          placeholder="Все статусы"
          aria-label="Фильтр по статусу"
          data={Object.entries(STATUS).map(([value, s]) => ({ value, label: s.label }))}
          value={status}
          onChange={(v) => {
            setPage(1);
            setStatus(v);
          }}
          clearable
          w={200}
        />
      </Group>
      {log.isPending ? (
        <LoadingState variant="table" />
      ) : log.isError ? (
        <ErrorState error={log.error} onRetry={() => void log.refetch()} />
      ) : log.data.items.length === 0 ? (
        <EmptyState title="Записей нет" description="Вызовов с такими условиями не найдено." />
      ) : (
        <>
          <Box className="table-scroll">
            <Table striped verticalSpacing="xs" fz="sm" miw={900}>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Время</Table.Th>
                  <Table.Th>Операция</Table.Th>
                  <Table.Th>Статус</Table.Th>
                  <Table.Th>Модель</Table.Th>
                  <Table.Th ta="right">Задержка</Table.Th>
                  <Table.Th>Пользователь</Table.Th>
                  <Table.Th>Ошибка</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {log.data.items.map((r) => {
                  const st = STATUS[r.status] ?? STATUS.error;
                  return (
                    <Table.Tr key={r.id}>
                      <Table.Td style={{ whiteSpace: 'nowrap' }}>{formatDateTime(r.created_at)}</Table.Td>
                      <Table.Td>{OPERATION_LABELS[r.operation] ?? r.operation}</Table.Td>
                      <Table.Td>
                        <Group gap={4} wrap="nowrap">
                          <Badge variant="light" color={st.color} tt="none" leftSection={<st.icon size={12} />}>
                            {st.label}
                          </Badge>
                          {r.cached && (
                            <Badge variant="default" tt="none" size="sm">
                              кэш
                            </Badge>
                          )}
                        </Group>
                      </Table.Td>
                      <Table.Td>{[r.provider, r.model].filter(Boolean).join(' / ') || '—'}</Table.Td>
                      <Table.Td ta="right" style={{ whiteSpace: 'nowrap' }}>
                        {r.latency_ms !== null ? `${formatNumber(r.latency_ms, 0)} мс` : '—'}
                      </Table.Td>
                      <Table.Td>{r.user_email ?? '—'}</Table.Td>
                      <Table.Td maw={240}>
                        {r.error_text ? (
                          <Tooltip label={r.error_text} multiline w={320} withArrow>
                            <Text fz="xs" c="red" lineClamp={1}>
                              {r.error_text}
                            </Text>
                          </Tooltip>
                        ) : (
                          '—'
                        )}
                      </Table.Td>
                    </Table.Tr>
                  );
                })}
              </Table.Tbody>
            </Table>
          </Box>
          <Group justify="space-between">
            <Text fz="sm" c="dimmed">
              Всего: {log.data.total}
            </Text>
            {log.data.total > log.data.page_size && (
              <Pagination total={Math.ceil(log.data.total / log.data.page_size)} value={page} onChange={setPage} />
            )}
          </Group>
        </>
      )}
    </Stack>
  );
}
