import { useState, type ReactNode } from 'react';
import { ActionIcon, Badge, Button, CloseButton, Group, Modal, Select, Stack, Switch, Text, TextInput, Tooltip } from '@mantine/core';
import { notifications } from '@mantine/notifications';
import { IconArchive, IconArchiveOff, IconPencil, IconPlus, IconSearch } from '@tabler/icons-react';
import { errorText } from '../../api/client';
import { useArchive, useKbCities, type KbEntity } from '../../api/queries/kb';
import { ActionError } from '../../components/states';

export function KbToolbar({
  search,
  onSearch,
  archived,
  onArchived,
  onCreate,
  createLabel,
  filters,
}: {
  search: string;
  onSearch: (v: string) => void;
  archived: boolean;
  onArchived: (v: boolean) => void;
  onCreate: () => void;
  createLabel: string;
  filters?: ReactNode;
}) {
  return (
    <Group justify="space-between" gap="sm" mb="md" wrap="wrap">
      <Group gap="sm" wrap="wrap" style={{ flex: '1 1 420px' }}>
        <TextInput
          placeholder="Поиск по названию"
          aria-label="Поиск по названию"
          leftSection={<IconSearch size={16} />}
          value={search}
          onChange={(e) => onSearch(e.currentTarget.value)}
          rightSection={search ? <CloseButton size="sm" aria-label="Очистить" onClick={() => onSearch('')} /> : null}
          w={260}
        />
        {filters}
        <Switch color="tour" label="Показать архив" checked={archived} onChange={(e) => onArchived(e.currentTarget.checked)} />
      </Group>
      <Button leftSection={<IconPlus size={18} />} onClick={onCreate}>
        {createLabel}
      </Button>
    </Group>
  );
}

export function StatusBadge({ archived }: { archived?: boolean }) {
  return archived ? (
    <Badge color="ink" variant="light" tt="none" leftSection={<IconArchive size={12} />}>
      В архиве
    </Badge>
  ) : (
    <Badge color="green" variant="light" tt="none">
      Активен
    </Badge>
  );
}

/** Кнопки «Изменить» и «В архив / Восстановить» для строки таблицы. */
export function RowActions({
  entity,
  id,
  name,
  archived,
  onEdit,
}: {
  entity: KbEntity;
  id: number;
  name: string;
  archived?: boolean;
  onEdit: () => void;
}) {
  const archive = useArchive();
  const [confirm, setConfirm] = useState(false);
  const run = async () => {
    try {
      await archive.mutateAsync({ entity, id, restore: Boolean(archived) });
      notifications.show({ color: 'green', title: archived ? 'Восстановлено' : 'Перемещено в архив', message: name });
      setConfirm(false);
    } catch (e) {
      if (archived) notifications.show({ color: 'red', title: 'Не удалось восстановить', message: errorText(e) });
    }
  };
  return (
    <Group gap={4} wrap="nowrap" justify="flex-end">
      <Tooltip label="Изменить" withArrow>
        <ActionIcon variant="subtle" color="tour" onClick={onEdit} aria-label={`Изменить «${name}»`}>
          <IconPencil size={18} />
        </ActionIcon>
      </Tooltip>
      {archived ? (
        <Tooltip label="Восстановить из архива" withArrow>
          <ActionIcon variant="subtle" color="green" onClick={() => void run()} loading={archive.isPending} aria-label={`Восстановить «${name}»`}>
            <IconArchiveOff size={18} />
          </ActionIcon>
        </Tooltip>
      ) : (
        <Tooltip label="В архив" withArrow>
          <ActionIcon variant="subtle" color="ink" onClick={() => setConfirm(true)} aria-label={`В архив «${name}»`}>
            <IconArchive size={18} />
          </ActionIcon>
        </Tooltip>
      )}
      <Modal opened={confirm} onClose={() => setConfirm(false)} title={<Text fw={700}>Переместить в архив?</Text>} centered>
        <Stack gap="md">
          <Text>
            «{name}» перестанет показываться в каталоге и участвовать в подборе. Объект можно будет восстановить, включив
            «Показать архив».
          </Text>
          <ActionError error={archive.error} />
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setConfirm(false)}>
              Отмена
            </Button>
            <Button leftSection={<IconArchive size={18} />} loading={archive.isPending} onClick={() => void run()}>
              В архив
            </Button>
          </Group>
        </Stack>
      </Modal>
    </Group>
  );
}

/** Выбор города (для отелей и достопримечательностей). */
export function CitySelect({
  value,
  onChange,
  label,
  placeholder,
  error,
  clearable,
  required,
  w,
}: {
  value: number | null;
  onChange: (v: number | null) => void;
  label?: string;
  placeholder?: string;
  error?: string;
  clearable?: boolean;
  required?: boolean;
  w?: number;
}) {
  const cities = useKbCities({ page: 1, page_size: 100, include_archived: false });
  const data = (cities.data?.items ?? []).map((c) => ({ value: String(c.id), label: `${c.name} (${c.country.name})` }));
  return (
    <Select
      label={label}
      placeholder={placeholder ?? (cities.isPending ? 'Загрузка…' : 'Выберите город')}
      aria-label={label ?? 'Город'}
      data={data}
      searchable
      clearable={clearable}
      nothingFoundMessage="Город не найден"
      value={value !== null ? String(value) : null}
      onChange={(v) => onChange(v ? Number(v) : null)}
      error={error}
      withAsterisk={required}
      w={w}
    />
  );
}
