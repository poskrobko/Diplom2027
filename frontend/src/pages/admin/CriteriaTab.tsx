import { useState } from 'react';
import { ActionIcon, Badge, Box, Button, Group, Modal, Stack, Switch, Table, Text, TextInput, Textarea, Tooltip } from '@mantine/core';
import { notifications } from '@mantine/notifications';
import { IconArrowDown, IconArrowUp, IconPencil } from '@tabler/icons-react';
import { errorText } from '../../api/client';
import { useAdminCriteria, useUpdateCriterion } from '../../api/queries/admin';
import type { AdminCriterion, CriterionValueSource } from '../../api/types';
import { ActionError, EmptyState, ErrorState, LoadingState } from '../../components/states';

const SOURCE_LABELS: Record<CriterionValueSource, string> = {
  expert: 'Оценка эксперта',
  computed: 'Расчёт сервера',
  catalog: 'Справочник',
  ai: 'ИИ-сервис',
};

function EditModal({ c, onClose }: { c: AdminCriterion; onClose: () => void }) {
  const update = useUpdateCriterion();
  const [name, setName] = useState(c.name);
  const [description, setDescription] = useState(c.description);
  const save = async () => {
    try {
      await update.mutateAsync({ code: c.code, patch: { name: name.trim(), description: description.trim() } });
      notifications.show({ color: 'green', title: 'Критерий сохранён', message: name });
      onClose();
    } catch {
      /* ниже */
    }
  };
  return (
    <Stack gap="md">
      <Text fz="sm" c="dimmed">
        Код: <b>{c.code}</b>. Название и описание показываются туристу в анкете и результатах.
      </Text>
      <TextInput label="Название" value={name} onChange={(e) => setName(e.currentTarget.value)} withAsterisk error={!name.trim() ? 'Укажите название' : undefined} />
      <Textarea label="Описание (подсказка)" autosize minRows={2} value={description} onChange={(e) => setDescription(e.currentTarget.value)} />
      <ActionError error={update.error} />
      <Group justify="flex-end">
        <Button variant="default" onClick={onClose}>
          Отмена
        </Button>
        <Button onClick={() => void save()} loading={update.isPending} disabled={!name.trim()}>
          Сохранить
        </Button>
      </Group>
    </Stack>
  );
}

export function CriteriaTab() {
  const criteria = useAdminCriteria();
  const update = useUpdateCriterion();
  const [editing, setEditing] = useState<AdminCriterion | null>(null);

  if (criteria.isPending) return <LoadingState variant="table" />;
  if (criteria.isError) return <ErrorState error={criteria.error} onRetry={() => void criteria.refetch()} />;
  if (criteria.data.length === 0) return <EmptyState title="Критериев нет" description="Справочник критериев пуст." />;

  const toggle = async (c: AdminCriterion, active: boolean) => {
    try {
      await update.mutateAsync({ code: c.code, patch: { is_active: active } });
      notifications.show({ color: 'green', title: active ? 'Критерий включён' : 'Критерий отключён', message: c.name });
    } catch (e) {
      notifications.show({ color: 'red', title: 'Не удалось изменить критерий', message: errorText(e) });
    }
  };

  const groups: { level: 'city' | 'hotel'; title: string }[] = [
    { level: 'city', title: 'Критерии выбора города' },
    { level: 'hotel', title: 'Критерии выбора отеля' },
  ];

  return (
    <Stack gap="xl">
      <Text fz="sm" c="dimmed">
        Отключённый критерий не показывается в анкете и не участвует в расчёте. Коды и направления критериев фиксированы.
      </Text>
      {groups.map((g) => (
        <Stack key={g.level} gap="sm">
          <Text fw={700}>{g.title}</Text>
          <Box className="table-scroll">
            <Table striped verticalSpacing="sm" miw={760}>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Критерий</Table.Th>
                  <Table.Th>Направление</Table.Th>
                  <Table.Th>Источник значения</Table.Th>
                  <Table.Th>Активен</Table.Th>
                  <Table.Th />
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {criteria.data
                  .filter((c) => c.level === g.level)
                  .sort((a, b) => (a.sort_order ?? 0) - (b.sort_order ?? 0))
                  .map((c) => (
                    <Table.Tr key={c.code} style={!c.is_active ? { opacity: 0.65 } : undefined}>
                      <Table.Td>
                        <Text fw={700} fz="sm">
                          {c.name}
                        </Text>
                        <Text fz="xs" c="dimmed" lineClamp={2}>
                          {c.description}
                        </Text>
                      </Table.Td>
                      <Table.Td>
                        <Badge variant="light" color={c.direction === 'max' ? 'green' : 'tour'} tt="none" leftSection={c.direction === 'max' ? <IconArrowUp size={12} /> : <IconArrowDown size={12} />}>
                          {c.direction === 'max' ? 'больше — лучше' : 'меньше — лучше'}
                        </Badge>
                      </Table.Td>
                      <Table.Td fz="sm">{SOURCE_LABELS[c.value_source] ?? c.value_source}</Table.Td>
                      <Table.Td>
                        <Switch color="green" checked={c.is_active} onChange={(e) => void toggle(c, e.currentTarget.checked)} aria-label={`Активность критерия ${c.name}`} />
                      </Table.Td>
                      <Table.Td>
                        <Tooltip label="Изменить название и описание" withArrow>
                          <ActionIcon variant="subtle" color="tour" onClick={() => setEditing(c)} aria-label={`Изменить «${c.name}»`}>
                            <IconPencil size={18} />
                          </ActionIcon>
                        </Tooltip>
                      </Table.Td>
                    </Table.Tr>
                  ))}
              </Table.Tbody>
            </Table>
          </Box>
        </Stack>
      ))}
      <Modal opened={editing !== null} onClose={() => setEditing(null)} title={<Text fw={700}>Редактирование критерия</Text>} size="lg">
        {editing && <EditModal c={editing} onClose={() => setEditing(null)} />}
      </Modal>
    </Stack>
  );
}
