import { Alert, Badge, Box, Button, Group, Stack, Table, Text } from '@mantine/core';
import { notifications } from '@mantine/notifications';
import { IconAlertTriangle, IconCircleCheck, IconDatabaseExport, IconLock } from '@tabler/icons-react';
import { errorText } from '../../api/client';
import { useBackups, useCreateBackup } from '../../api/queries/admin';
import { EmptyState, ErrorState, LoadingState } from '../../components/states';
import { formatBytes, formatDateTime } from '../../utils/format';

export function BackupsTab() {
  const backups = useBackups();
  const create = useCreateBackup();

  const run = async () => {
    try {
      const b = await create.mutateAsync();
      notifications.show({
        color: b.status === 'ok' ? 'green' : 'red',
        title: b.status === 'ok' ? 'Резервная копия создана' : 'Резервное копирование завершилось с ошибкой',
        message: b.file_name,
      });
    } catch (e) {
      notifications.show({ color: 'red', title: 'Не удалось создать копию', message: errorText(e) });
    }
  };

  return (
    <Stack gap="md">
      <Group justify="space-between" align="flex-start" wrap="wrap">
        <Group gap={8} wrap="nowrap" maw={640}>
          <IconLock size={20} color="var(--c-ink-muted)" style={{ flexShrink: 0 }} />
          <Text fz="sm" c="dimmed">
            Копия базы данных создаётся pg_dump и шифруется AES-256-GCM. Хранятся последние 14 копий. Восстановление выполняется
            скриптом restore.ps1 при остановленных клиентах.
          </Text>
        </Group>
        <Button leftSection={<IconDatabaseExport size={18} />} onClick={() => void run()} loading={create.isPending}>
          Создать копию
        </Button>
      </Group>
      {create.isPending && (
        <Alert color="amber" variant="light">
          Выполняется резервное копирование — это может занять до минуты.
        </Alert>
      )}
      {backups.isPending ? (
        <LoadingState variant="table" />
      ) : backups.isError ? (
        <ErrorState error={backups.error} onRetry={() => void backups.refetch()} />
      ) : backups.data.length === 0 ? (
        <EmptyState title="Копий пока нет" description="Создайте первую резервную копию базы данных." icon={<IconDatabaseExport size={34} />} />
      ) : (
        <Box className="table-scroll">
          <Table striped verticalSpacing="sm" miw={680}>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Файл</Table.Th>
                <Table.Th>Создана</Table.Th>
                <Table.Th ta="right">Размер</Table.Th>
                <Table.Th>Статус</Table.Th>
                <Table.Th>Кем</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {backups.data.map((b) => (
                <Table.Tr key={b.id}>
                  <Table.Td fw={600} style={{ fontFamily: 'ui-monospace, Consolas, monospace', fontSize: 13 }}>
                    {b.file_name}
                  </Table.Td>
                  <Table.Td style={{ whiteSpace: 'nowrap' }}>{formatDateTime(b.created_at)}</Table.Td>
                  <Table.Td ta="right">{formatBytes(b.size_bytes)}</Table.Td>
                  <Table.Td>
                    {b.status === 'ok' ? (
                      <Badge color="green" variant="light" tt="none" leftSection={<IconCircleCheck size={12} />}>
                        Успешно
                      </Badge>
                    ) : (
                      <Badge color="red" variant="light" tt="none" leftSection={<IconAlertTriangle size={12} />}>
                        Ошибка
                      </Badge>
                    )}
                  </Table.Td>
                  <Table.Td>{b.created_by_email ?? 'Планировщик'}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Box>
      )}
    </Stack>
  );
}
