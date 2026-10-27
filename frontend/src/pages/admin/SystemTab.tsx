import { Badge, Button, Card, Group, SimpleGrid, Stack, Table, Text, ThemeIcon, Title } from '@mantine/core';
import { IconBrain, IconCircleCheck, IconCircleX, IconDatabase, IconFlag, IconRefresh, IconServer, IconVectorTriangle } from '@tabler/icons-react';
import { useSystemInfo } from '../../api/queries/admin';
import { useAppConfig } from '../../config/ConfigContext';
import { ErrorState, LoadingState } from '../../components/states';
import { FEATURE_NAMES } from '../../data/reference';

const OK_VALUES = new Set(['ok', 'up', 'available', 'online', 'healthy', 'true']);

function isOk(v: unknown): boolean {
  if (typeof v === 'boolean') return v;
  return typeof v === 'string' && OK_VALUES.has(v.toLowerCase());
}

const FIELD_LABELS: Record<string, string> = {
  status: 'Состояние',
  version: 'Версия',
  server_version: 'Версия сервера',
  database: 'База данных',
  name: 'Имя',
  host: 'Узел',
  port: 'Порт',
  size: 'Размер',
  size_bytes: 'Размер, байт',
  migration: 'Миграция',
  revision: 'Ревизия миграций',
  provider: 'Провайдер',
  model: 'Модель',
  url: 'Адрес',
  base_url: 'Адрес',
  dim: 'Размерность',
  latency_ms: 'Задержка, мс',
  error: 'Ошибка',
  detail: 'Подробности',
};

function renderValue(v: unknown): string {
  if (v === null || v === undefined || v === '') return '—';
  if (typeof v === 'boolean') return v ? 'да' : 'нет';
  if (typeof v === 'object') return JSON.stringify(v);
  return String(v);
}

function NodeCard({ title, icon: Icon, data }: { title: string; icon: typeof IconServer; data: Record<string, unknown> | undefined | null }) {
  const status = data && 'status' in data ? data.status : data ? 'ok' : 'unavailable';
  const ok = isOk(status);
  const entries = Object.entries(data ?? {}).filter(([k, v]) => k !== 'status' && (typeof v !== 'object' || v === null));
  return (
    <Card withBorder shadow="none">
      <Group justify="space-between" mb="sm" wrap="nowrap">
        <Group gap="sm" wrap="nowrap">
          <ThemeIcon variant="light" color={ok ? 'green' : 'red'} size={38} radius="md">
            <Icon size={20} />
          </ThemeIcon>
          <Title order={4}>{title}</Title>
        </Group>
        <Badge color={ok ? 'green' : 'red'} variant="light" tt="none" leftSection={ok ? <IconCircleCheck size={12} /> : <IconCircleX size={12} />}>
          {ok ? 'Работает' : 'Недоступен'}
        </Badge>
      </Group>
      {entries.length > 0 ? (
        <Table fz="sm" verticalSpacing={4}>
          <Table.Tbody>
            {entries.map(([k, v]) => (
              <Table.Tr key={k}>
                <Table.Td c="dimmed" w="45%">
                  {FIELD_LABELS[k] ?? k}
                </Table.Td>
                <Table.Td fw={600} style={{ wordBreak: 'break-word' }}>
                  {renderValue(v)}
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      ) : (
        <Text fz="sm" c="dimmed">
          Подробности не переданы.
        </Text>
      )}
    </Card>
  );
}

export function SystemTab() {
  const info = useSystemInfo();
  const { config } = useAppConfig();
  if (info.isPending) return <LoadingState />;
  if (info.isError) return <ErrorState error={info.error} onRetry={() => void info.refetch()} />;
  const s = info.data;
  const ai = s.ai_service ?? { status: 'unavailable' };
  const { llm, embeddings, ...aiRest } = ai;

  return (
    <Stack gap="lg">
      <Group justify="space-between">
        <Text>
          Редакция: <b>{s.edition === 'diploma' ? 'дипломная' : 'курсовая'}</b> · методы ранжирования: {config.methods.join(', ').toUpperCase()}
        </Text>
        <Button variant="subtle" leftSection={<IconRefresh size={18} />} onClick={() => void info.refetch()} loading={info.isFetching}>
          Обновить
        </Button>
      </Group>
      <SimpleGrid cols={{ base: 1, md: 2 }} spacing="md">
        <NodeCard title="Сервер приложения" icon={IconServer} data={{ status: 'ok', edition: s.edition }} />
        <NodeCard title="СУБД PostgreSQL" icon={IconDatabase} data={s.db as Record<string, unknown>} />
        <NodeCard title="Интеллектуальный сервис" icon={IconBrain} data={aiRest as Record<string, unknown>} />
        <NodeCard title="Языковая модель" icon={IconBrain} data={(llm as Record<string, unknown>) ?? { status: ai.status }} />
        <NodeCard title="Модель эмбеддингов" icon={IconVectorTriangle} data={(embeddings as Record<string, unknown>) ?? { status: ai.status }} />
        <Card withBorder shadow="none">
          <Group gap="sm" mb="sm">
            <ThemeIcon variant="light" color="tour" size={38} radius="md">
              <IconFlag size={20} />
            </ThemeIcon>
            <Title order={4}>Флаги функций</Title>
          </Group>
          <Stack gap={4}>
            {Object.entries(FEATURE_NAMES).map(([flag, name]) => {
              const on = config.features[flag as keyof typeof config.features] === true;
              return (
                <Group key={flag} justify="space-between" wrap="nowrap">
                  <Text fz="sm">{name}</Text>
                  <Badge size="sm" variant={on ? 'light' : 'default'} color={on ? 'green' : 'gray'} tt="none">
                    {on ? 'включено' : 'выключено'}
                  </Badge>
                </Group>
              );
            })}
          </Stack>
        </Card>
      </SimpleGrid>
    </Stack>
  );
}
