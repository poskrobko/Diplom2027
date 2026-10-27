import { useEffect, useState } from 'react';
import { Box, Button, Group, Modal, Select, Stack, Table, Text, TextInput, Textarea } from '@mantine/core';
import { notifications } from '@mantine/notifications';
import { zodResolver } from '@hookform/resolvers/zod';
import { Controller, useForm } from 'react-hook-form';
import { z } from 'zod';
import { useKbCountries, useKbCountry, useSaveCountry } from '../../api/queries/kb';
import type { CountryShort } from '../../api/types';
import { VisaBadge } from '../../components/badges';
import { ActionError, EmptyState, ErrorState, LoadingState } from '../../components/states';
import { VISA_REGIMES } from '../../data/reference';
import { applyServerErrors } from '../../utils/forms';
import { KbToolbar, RowActions, StatusBadge } from './common';

const schema = z.object({
  name: z.string().trim().min(1, 'Укажите название').max(100),
  iso_code: z
    .string()
    .trim()
    .regex(/^[A-Za-z]{2}$/, 'Две латинские буквы, например TR')
    .transform((v) => v.toUpperCase()),
  visa_regime: z.enum(['none', 'on_arrival', 'evisa', 'required']),
  currency_code: z
    .string()
    .trim()
    .regex(/^[A-Za-z]{3}$/, 'Три латинские буквы, например EUR')
    .transform((v) => v.toUpperCase()),
  description: z.string().max(5000, 'Не более 5000 символов'),
});
type FormIn = z.input<typeof schema>;
type FormOut = z.output<typeof schema>;

function CountryForm({ id, onClose }: { id: number | null; onClose: () => void }) {
  const existing = useKbCountry(id);
  const save = useSaveCountry();
  const form = useForm<FormIn, unknown, FormOut>({
    resolver: zodResolver(schema),
    defaultValues: { name: '', iso_code: '', visa_regime: 'none', currency_code: '', description: '' },
  });
  useEffect(() => {
    if (existing.data) {
      const c = existing.data;
      form.reset({ name: c.name, iso_code: c.iso_code, visa_regime: c.visa_regime, currency_code: c.currency_code, description: c.description ?? '' });
    }
  }, [existing.data, form]);

  const onSubmit = form.handleSubmit(async (values) => {
    try {
      await save.mutateAsync({ id, input: values });
      notifications.show({ color: 'green', title: id ? 'Страна сохранена' : 'Страна добавлена', message: values.name });
      onClose();
    } catch (e) {
      applyServerErrors(e, form.setError, ['name', 'iso_code', 'visa_regime', 'currency_code', 'description']);
    }
  });

  if (id !== null && existing.isPending) return <LoadingState variant="table" count={4} />;
  if (id !== null && existing.isError) return <ErrorState error={existing.error} onRetry={() => void existing.refetch()} />;
  const e = form.formState.errors;
  return (
    <form onSubmit={onSubmit} noValidate>
      <Stack gap="md">
        <TextInput label="Название" withAsterisk {...form.register('name')} error={e.name?.message} />
        <Group grow align="flex-start">
          <TextInput label="Код ISO" placeholder="TR" maxLength={2} withAsterisk {...form.register('iso_code')} error={e.iso_code?.message} />
          <TextInput label="Валюта" placeholder="TRY" maxLength={3} withAsterisk {...form.register('currency_code')} error={e.currency_code?.message} />
        </Group>
        <Controller
          control={form.control}
          name="visa_regime"
          render={({ field }) => (
            <Select
              label="Визовый режим для граждан Беларуси"
              data={VISA_REGIMES.map((v) => ({ value: v.code, label: v.name }))}
              value={field.value}
              onChange={(v) => field.onChange(v ?? 'none')}
              allowDeselect={false}
              withAsterisk
            />
          )}
        />
        <Textarea label="Описание" autosize minRows={3} maxRows={10} {...form.register('description')} error={e.description?.message} />
        <ActionError error={save.error} />
        <Group justify="flex-end">
          <Button variant="default" onClick={onClose}>
            Отмена
          </Button>
          <Button type="submit" loading={save.isPending}>
            Сохранить
          </Button>
        </Group>
      </Stack>
    </form>
  );
}

export function CountriesTab() {
  const [archived, setArchived] = useState(false);
  const [search, setSearch] = useState('');
  const [editing, setEditing] = useState<number | null | 'new'>(null);
  const countries = useKbCountries(archived);
  const q = search.trim().toLowerCase();
  const rows: CountryShort[] = (countries.data ?? []).filter((c) => !q || c.name.toLowerCase().includes(q) || c.iso_code.toLowerCase() === q);

  return (
    <>
      <KbToolbar
        search={search}
        onSearch={setSearch}
        archived={archived}
        onArchived={setArchived}
        onCreate={() => setEditing('new')}
        createLabel="Добавить страну"
      />
      {countries.isPending ? (
        <LoadingState variant="table" />
      ) : countries.isError ? (
        <ErrorState error={countries.error} onRetry={() => void countries.refetch()} />
      ) : rows.length === 0 ? (
        <EmptyState title={q ? 'Ничего не найдено' : 'Стран пока нет'} description={q ? 'Измените условие поиска.' : 'Добавьте первую страну.'} />
      ) : (
        <Box className="table-scroll">
          <Table striped highlightOnHover verticalSpacing="sm" miw={720}>
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Страна</Table.Th>
                <Table.Th>ISO</Table.Th>
                <Table.Th>Визовый режим</Table.Th>
                <Table.Th ta="right">Городов</Table.Th>
                <Table.Th>Статус</Table.Th>
                <Table.Th />
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {rows.map((c) => (
                <Table.Tr key={c.id} style={c.is_archived ? { opacity: 0.7 } : undefined}>
                  <Table.Td fw={700}>{c.name}</Table.Td>
                  <Table.Td>{c.iso_code}</Table.Td>
                  <Table.Td>
                    <VisaBadge regime={c.visa_regime} label={c.visa_regime_label} />
                  </Table.Td>
                  <Table.Td ta="right">{c.cities_count}</Table.Td>
                  <Table.Td>
                    <StatusBadge archived={c.is_archived} />
                  </Table.Td>
                  <Table.Td>
                    <RowActions entity="countries" id={c.id} name={c.name} archived={c.is_archived} onEdit={() => setEditing(c.id)} />
                  </Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Box>
      )}
      <Text fz="sm" c="dimmed" mt="sm">
        Всего: {rows.length}
      </Text>
      <Modal
        opened={editing !== null}
        onClose={() => setEditing(null)}
        title={<Text fw={700}>{editing === 'new' ? 'Новая страна' : 'Редактирование страны'}</Text>}
        size="lg"
      >
        {editing !== null && <CountryForm id={editing === 'new' ? null : editing} onClose={() => setEditing(null)} />}
      </Modal>
    </>
  );
}
