import { useState } from 'react';
import { Badge, Box, Button, Group, Modal, NumberInput, Pagination, Select, SimpleGrid, Stack, Table, Text, TextInput, Textarea } from '@mantine/core';
import { useDebouncedValue } from '@mantine/hooks';
import { notifications } from '@mantine/notifications';
import { zodResolver } from '@hookform/resolvers/zod';
import { Controller, useForm, useWatch } from 'react-hook-form';
import { z } from 'zod';
import { useKbAttractions, useSaveAttraction } from '../../api/queries/kb';
import type { Attraction } from '../../api/types';
import { ActionError, EmptyState, ErrorState, LoadingState } from '../../components/states';
import { ATTRACTION_CATEGORIES } from '../../data/reference';
import { formatDuration, formatMoney } from '../../utils/format';
import { applyServerErrors } from '../../utils/forms';
import { CitySelect, KbToolbar, RowActions, StatusBadge } from './common';
import { OsmLookupSlot } from '../../features/slots';

const PAGE_SIZE = 20;
const n = (msg: string) => z.number({ error: msg });

const schema = z.object({
  city_id: n('Выберите город'),
  category_code: z.string({ error: 'Выберите категорию' }).min(1, 'Выберите категорию'),
  name: z.string().trim().min(1, 'Укажите название').max(150),
  description: z.string().trim().min(1, 'Добавьте описание — по нему строится смысловой вектор').max(5000),
  latitude: z.number().min(-90).max(90).nullable(),
  longitude: z.number().min(-180).max(180).nullable(),
  visit_duration_min: n('Укажите длительность').int().positive('Больше 0'),
  price_byn: n('Укажите цену (0 — бесплатно)').min(0, 'Не меньше 0'),
  popularity: n('Укажите популярность').int().min(1, 'От 1 до 10').max(10, 'От 1 до 10'),
  opening_hours: z.string().max(255).nullable(),
});
type FormValues = z.infer<typeof schema>;
type NumKey = 'latitude' | 'longitude' | 'visit_duration_min' | 'price_byn' | 'popularity';

function AttractionForm({ item, onClose }: { item: Attraction | null; onClose: () => void }) {
  const save = useSaveAttraction();
  const form = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: item
      ? {
          city_id: item.city_id,
          category_code: item.category.code,
          name: item.name,
          description: item.description,
          latitude: item.latitude,
          longitude: item.longitude,
          visit_duration_min: item.visit_duration_min,
          price_byn: item.price_byn,
          popularity: item.popularity,
          opening_hours: item.opening_hours,
        }
      : { name: '', description: '', latitude: null, longitude: null, price_byn: 0, popularity: 5, visit_duration_min: 60, opening_hours: null },
  });
  const [watchName, watchCity] = useWatch({ control: form.control, name: ['name', 'city_id'] });
  const onSubmit = form.handleSubmit(async (values) => {
    try {
      await save.mutateAsync({ id: item?.id ?? null, input: { ...values, opening_hours: values.opening_hours?.trim() || null } });
      notifications.show({
        color: 'green',
        title: item ? 'Достопримечательность сохранена' : 'Достопримечательность добавлена',
        message: 'Смысловой вектор будет пересчитан автоматически или по кнопке «Пересчитать векторы».',
      });
      onClose();
    } catch (e) {
      applyServerErrors(e, form.setError, Object.keys(schema.shape));
    }
  });
  const numberField = (name: NumKey, label: string, props: Record<string, unknown> = {}, required = true) => (
    <Controller
      control={form.control}
      name={name}
      render={({ field, fieldState }) => (
        <NumberInput
          label={label}
          withAsterisk={required}
          decimalSeparator=","
          value={field.value ?? ''}
          onChange={(v) => field.onChange(v === '' ? (required ? undefined : null) : Number(v))}
          error={fieldState.error?.message}
          {...props}
        />
      )}
    />
  );
  return (
    <form onSubmit={onSubmit} noValidate>
      <Stack gap="md">
        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          <Controller
            control={form.control}
            name="city_id"
            render={({ field, fieldState }) => (
              <CitySelect label="Город" required value={field.value ?? null} onChange={(v) => field.onChange(v ?? undefined)} error={fieldState.error?.message} />
            )}
          />
          <Controller
            control={form.control}
            name="category_code"
            render={({ field, fieldState }) => (
              <Select
                label="Категория"
                withAsterisk
                data={ATTRACTION_CATEGORIES.map((c) => ({ value: c.code, label: c.name }))}
                value={field.value ?? null}
                onChange={(v) => field.onChange(v ?? '')}
                error={fieldState.error?.message}
              />
            )}
          />
        </SimpleGrid>
        <TextInput label="Название" withAsterisk {...form.register('name')} error={form.formState.errors.name?.message} />
        <Textarea
          label="Описание"
          withAsterisk
          autosize
          minRows={3}
          maxRows={8}
          {...form.register('description')}
          error={form.formState.errors.description?.message}
        />
        <SimpleGrid cols={{ base: 1, sm: 3 }}>
          {numberField('visit_duration_min', 'Длительность, мин', { min: 1, allowDecimal: false, step: 15 })}
          {numberField('price_byn', 'Билет, \uE000', { min: 0, decimalScale: 2 })}
          {numberField('popularity', 'Популярность (1–10)', { min: 1, max: 10, allowDecimal: false })}
          {numberField('latitude', 'Широта', { decimalScale: 6 }, false)}
          {numberField('longitude', 'Долгота', { decimalScale: 6 }, false)}
        </SimpleGrid>
        <OsmLookupSlot
          query={watchName ?? ''}
          cityId={watchCity ?? null}
          fills="координаты и часы работы (если они есть в OpenStreetMap)"
          onPick={(c) => {
            if (!form.getValues('name')?.trim()) form.setValue('name', c.name, { shouldDirty: true });
            form.setValue('latitude', c.lat, { shouldDirty: true, shouldValidate: true });
            form.setValue('longitude', c.lon, { shouldDirty: true, shouldValidate: true });
            if (c.opening_hours) form.setValue('opening_hours', c.opening_hours, { shouldDirty: true });
          }}
        />
        <Controller
          control={form.control}
          name="opening_hours"
          render={({ field }) => (
            <TextInput
              label="Часы работы (формат OpenStreetMap)"
              placeholder="Mo-Su 09:00-18:00"
              description="Необязательно; используется в дипломной версии для маршрута по дням"
              value={field.value ?? ''}
              onChange={(e) => field.onChange(e.currentTarget.value || null)}
            />
          )}
        />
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

export function AttractionsTab() {
  const [archived, setArchived] = useState(false);
  const [search, setSearch] = useState('');
  const [cityId, setCityId] = useState<number | null>(null);
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<Attraction | null | 'new'>(null);
  const [debounced] = useDebouncedValue(search.trim(), 300);
  const list = useKbAttractions({ include_archived: archived, search: debounced || undefined, city_id: cityId ?? undefined, page, page_size: PAGE_SIZE });

  return (
    <>
      <KbToolbar
        search={search}
        onSearch={(v) => {
          setPage(1);
          setSearch(v);
        }}
        archived={archived}
        onArchived={(v) => {
          setPage(1);
          setArchived(v);
        }}
        onCreate={() => setEditing('new')}
        createLabel="Добавить место"
        filters={
          <CitySelect
            value={cityId}
            onChange={(v) => {
              setPage(1);
              setCityId(v);
            }}
            placeholder="Все города"
            clearable
            w={220}
          />
        }
      />
      {list.isPending ? (
        <LoadingState variant="table" />
      ) : list.isError ? (
        <ErrorState error={list.error} onRetry={() => void list.refetch()} />
      ) : list.data.items.length === 0 ? (
        <EmptyState title="Достопримечательности не найдены" description="Измените условия поиска или добавьте место." />
      ) : (
        <>
          <Box className="table-scroll">
            <Table striped highlightOnHover verticalSpacing="sm" miw={820}>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Название</Table.Th>
                  <Table.Th>Категория</Table.Th>
                  <Table.Th ta="right">Длительность</Table.Th>
                  <Table.Th ta="right">Билет</Table.Th>
                  <Table.Th ta="right">Популярность</Table.Th>
                  <Table.Th>Статус</Table.Th>
                  <Table.Th />
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {list.data.items.map((a) => (
                  <Table.Tr key={a.id} style={a.is_archived ? { opacity: 0.7 } : undefined}>
                    <Table.Td fw={700}>{a.name}</Table.Td>
                    <Table.Td>
                      <Badge variant="light" color="amber" tt="none">
                        {a.category.name}
                      </Badge>
                    </Table.Td>
                    <Table.Td ta="right">{formatDuration(a.visit_duration_min)}</Table.Td>
                    <Table.Td ta="right">{a.price_byn > 0 ? formatMoney(a.price_byn) : 'Бесплатно'}</Table.Td>
                    <Table.Td ta="right">{a.popularity}/10</Table.Td>
                    <Table.Td>
                      <StatusBadge archived={a.is_archived} />
                    </Table.Td>
                    <Table.Td>
                      <RowActions entity="attractions" id={a.id} name={a.name} archived={a.is_archived} onEdit={() => setEditing(a)} />
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Box>
          <Group justify="space-between" mt="sm">
            <Text fz="sm" c="dimmed">
              Всего: {list.data.total}
            </Text>
            {list.data.total > PAGE_SIZE && <Pagination total={Math.ceil(list.data.total / PAGE_SIZE)} value={page} onChange={setPage} />}
          </Group>
        </>
      )}
      <Modal
        opened={editing !== null}
        onClose={() => setEditing(null)}
        size="lg"
        title={<Text fw={700}>{editing === 'new' ? 'Новая достопримечательность' : 'Редактирование достопримечательности'}</Text>}
      >
        {editing !== null && <AttractionForm item={editing === 'new' ? null : editing} onClose={() => setEditing(null)} />}
      </Modal>
    </>
  );
}
