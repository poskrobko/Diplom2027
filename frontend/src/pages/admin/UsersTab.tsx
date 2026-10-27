import { useState } from 'react';
import { Badge, Box, CloseButton, Group, Pagination, Select, Switch, Table, Text, TextInput, Tooltip } from '@mantine/core';
import { useDebouncedValue } from '@mantine/hooks';
import { notifications } from '@mantine/notifications';
import { IconSearch } from '@tabler/icons-react';
import { errorText } from '../../api/client';
import { useAdminUsers, useUpdateUser } from '../../api/queries/admin';
import type { Role, User } from '../../api/types';
import { useAuth } from '../../auth/AuthContext';
import { ROLE_LABELS } from '../../auth/roles';
import { EmptyState, ErrorState, LoadingState } from '../../components/states';
import { formatDate } from '../../utils/format';

const ROLE_OPTIONS = (Object.keys(ROLE_LABELS) as Role[]).map((r) => ({ value: r, label: ROLE_LABELS[r] }));

function UserRow({ u, isSelf }: { u: User; isSelf: boolean }) {
  const update = useUpdateUser();
  const patch = async (p: { role?: Role; is_active?: boolean }, message: string) => {
    try {
      await update.mutateAsync({ id: u.id, patch: p });
      notifications.show({ color: 'green', title: 'Изменения сохранены', message });
    } catch (e) {
      notifications.show({ color: 'red', title: 'Не удалось изменить пользователя', message: errorText(e) });
    }
  };
  return (
    <Table.Tr style={!u.is_active ? { opacity: 0.7 } : undefined}>
      <Table.Td>
        <Text fw={700} fz="sm">
          {u.full_name}
          {isSelf && (
            <Badge ml={6} size="xs" variant="light" color="tour" tt="none">
              это вы
            </Badge>
          )}
        </Text>
        <Text fz="xs" c="dimmed">
          {u.email}
        </Text>
      </Table.Td>
      <Table.Td>
        <Tooltip label="Нельзя изменить собственную роль" disabled={!isSelf} withArrow>
          <Select
            size="xs"
            w={170}
            data={ROLE_OPTIONS}
            value={u.role}
            allowDeselect={false}
            disabled={isSelf || update.isPending}
            onChange={(v) => v && v !== u.role && void patch({ role: v as Role }, `${u.full_name}: роль «${ROLE_LABELS[v as Role]}»`)}
            aria-label={`Роль пользователя ${u.full_name}`}
          />
        </Tooltip>
      </Table.Td>
      <Table.Td>
        <Switch
          color="green"
          checked={u.is_active}
          disabled={isSelf || update.isPending}
          onChange={(e) => void patch({ is_active: e.currentTarget.checked }, `${u.full_name}: ${e.currentTarget.checked ? 'разблокирован' : 'заблокирован'}`)}
          label={u.is_active ? 'Активен' : 'Заблокирован'}
          aria-label={`Активность пользователя ${u.full_name}`}
        />
      </Table.Td>
      <Table.Td>{formatDate(u.created_at)}</Table.Td>
    </Table.Tr>
  );
}

export function UsersTab() {
  const { user } = useAuth();
  const [search, setSearch] = useState('');
  const [role, setRole] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [debounced] = useDebouncedValue(search.trim(), 300);
  const users = useAdminUsers({ search: debounced || undefined, role: role ?? undefined, page });

  return (
    <>
      <Group gap="sm" mb="md">
        <TextInput
          placeholder="Поиск по имени или email"
          aria-label="Поиск пользователей"
          leftSection={<IconSearch size={16} />}
          value={search}
          onChange={(e) => {
            setPage(1);
            setSearch(e.currentTarget.value);
          }}
          rightSection={search ? <CloseButton size="sm" aria-label="Очистить" onClick={() => setSearch('')} /> : null}
          w={280}
        />
        <Select
          placeholder="Все роли"
          aria-label="Фильтр по роли"
          data={ROLE_OPTIONS}
          value={role}
          onChange={(v) => {
            setPage(1);
            setRole(v);
          }}
          clearable
          w={180}
        />
      </Group>
      {users.isPending ? (
        <LoadingState variant="table" />
      ) : users.isError ? (
        <ErrorState error={users.error} onRetry={() => void users.refetch()} />
      ) : users.data.items.length === 0 ? (
        <EmptyState title="Пользователи не найдены" description="Измените условия поиска." />
      ) : (
        <>
          <Box className="table-scroll">
            <Table striped verticalSpacing="sm" miw={680}>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Пользователь</Table.Th>
                  <Table.Th>Роль</Table.Th>
                  <Table.Th>Доступ</Table.Th>
                  <Table.Th>Зарегистрирован</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {users.data.items.map((u) => (
                  <UserRow key={u.id} u={u} isSelf={u.id === user?.id} />
                ))}
              </Table.Tbody>
            </Table>
          </Box>
          <Group justify="space-between" mt="sm">
            <Text fz="sm" c="dimmed">
              Всего: {users.data.total}
            </Text>
            {users.data.total > users.data.page_size && (
              <Pagination total={Math.ceil(users.data.total / users.data.page_size)} value={page} onChange={setPage} />
            )}
          </Group>
        </>
      )}
    </>
  );
}
