import { useState } from 'react';
import { Box, Button, Chip, Group, Modal, NumberInput, Pagination, SimpleGrid, Stack, Table, Text, TextInput, Textarea } from '@mantine/core';
import { useDebouncedValue } from '@mantine/hooks';
import { notifications } from '@mantine/notifications';
import { zodResolver } from '@hookform/resolvers/zod';
import { Controller, useForm, useWatch } from 'react-hook-form';
import { z } from 'zod';
import { useKbHotels, useSaveHotel } from '../../api/queries/kb';
import type { Hotel } from '../../api/types';
import { Stars } from '../../components/badges';
import { ActionError, EmptyState, ErrorState, LoadingState } from '../../components/states';
import { AMENITIES } from '../../data/reference';
import { formatKm, formatMoney, formatNumber } from '../../utils/format';
import { applyServerErrors } from '../../utils/forms';
import { CitySelect, KbToolbar, RowActions, StatusBadge } from './common';
import { OsmLookupSlot } from '../../features/slots';

const PAGE_SIZE = 20;
const n = (msg: string) => z.number({ error: msg });

const schema = z.object({
  city_id: n('Выберите город'),
  name: z.string().trim().min(1, 'Укажите название').max(150),
  stars: n('Укажите звёздность').int().min(1, 'От 1 до 5').max(5, 'От 1 до 5'),
  rating: n('Укажите рейтинг').min(0, 'От 0 до 10').max(10, 'От 0 до 10'),
  price_per_night_byn: n('Укажите цену').positive('Больше 0'),
  distance_center_km: n('Укажите расстояние').min(0, 'Не меньше 0'),
  latitude: z.number().min(-90).max(90).nullable(),
  longitude: z.number().min(-180).max(180).nullable(),
  description: z.string().max(5000),
  amenity_codes: z.array(z.string()),
});
type FormValues = z.infer<typeof schema>;
type NumKey = 'stars' | 'rating' | 'price_per_night_byn' | 'distance_center_km' | 'latitude' | 'longitude';

function HotelForm({ hotel, onClose }: { hotel: Hotel | null; onClose: () => void }) {
  const save = useSaveHotel();
  const form = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: hotel
      ? {
          city_id: hotel.city_id,
          name: hotel.name,
          stars: hotel.stars,
          rating: hotel.rating,
          price_per_night_byn: hotel.price_per_night_byn,
          distance_center_km: hotel.distance_center_km,
          latitude: hotel.latitude,
          longitude: hotel.longitude,
          description: hotel.description ?? '',
          amenity_codes: hotel.amenities.map((a) => a.code),
        }
      : { name: '', description: '', latitude: null, longitude: null, amenity_codes: [], stars: 3 },
  });
  const [watchName, watchCity] = useWatch({ control: form.control, name: ['name', 'city_id'] });
  const onSubmit = form.handleSubmit(async (values) => {
    try {
      await save.mutateAsync({ id: hotel?.id ?? null, input: values });
      notifications.show({ color: 'green', title: hotel ? 'Отель сохранён' : 'Отель добавлен', message: values.name });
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
        <Controller
          control={form.control}
          name="city_id"
          render={({ field, fieldState }) => (
            <CitySelect label="Город" required value={field.value ?? null} onChange={(v) => field.onChange(v ?? undefined)} error={fieldState.error?.message} />
          )}
        />
        <TextInput label="Название" withAsterisk {...form.register('name')} error={form.formState.errors.name?.message} />
        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          {numberField('stars', 'Звёзд', { min: 1, max: 5, allowDecimal: false })}
          {numberField('rating', 'Рейтинг гостей (0–10)', { min: 0, max: 10, decimalScale: 1, step: 0.1 })}
          {numberField('price_per_night_byn', 'Цена номера за ночь, \uE000', { min: 0, decimalScale: 2 })}
          {numberField('distance_center_km', 'До центра, км', { min: 0, decimalScale: 2, step: 0.1 })}
          {numberField('latitude', 'Широта', { decimalScale: 6 }, false)}
          {numberField('longitude', 'Долгота', { decimalScale: 6 }, false)}
        </SimpleGrid>
        <OsmLookupSlot
          query={watchName ?? ''}
          cityId={watchCity ?? null}
          onPick={(c) => {
            if (!form.getValues('name')?.trim()) form.setValue('name', c.name, { shouldDirty: true });
            form.setValue('latitude', c.lat, { shouldDirty: true, shouldValidate: true });
            form.setValue('longitude', c.lon, { shouldDirty: true, shouldValidate: true });
          }}
        />
        <Controller
          control={form.control}
          name="amenity_codes"
          render={({ field }) => (
            <Stack gap={6}>
              <Text fz="sm" fw={600}>
                Удобства
              </Text>
              <Chip.Group multiple value={field.value} onChange={field.onChange}>
                <Group gap="xs">
                  {AMENITIES.map((a) => (
                    <Chip key={a.code} value={a.code} size="sm" color="tour" variant="light">
                      {a.name}
                    </Chip>
                  ))}
                </Group>
              </Chip.Group>
            </Stack>
          )}
        />
        <Textarea label="Описание" autosize minRows={3} maxRows={8} {...form.register('description')} />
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

export function HotelsTab() {
  const [archived, setArchived] = useState(false);
  const [search, setSearch] = useState('');
  const [cityId, setCityId] = useState<number | null>(null);
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<Hotel | null | 'new'>(null);
  const [debounced] = useDebouncedValue(search.trim(), 300);
  const hotels = useKbHotels({ include_archived: archived, search: debounced || undefined, city_id: cityId ?? undefined, page, page_size: PAGE_SIZE });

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
        createLabel="Добавить отель"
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
      {hotels.isPending ? (
        <LoadingState variant="table" />
      ) : hotels.isError ? (
        <ErrorState error={hotels.error} onRetry={() => void hotels.refetch()} />
      ) : hotels.data.items.length === 0 ? (
        <EmptyState title="Отели не найдены" description="Измените условия поиска или добавьте отель." />
      ) : (
        <>
          <Box className="table-scroll">
            <Table striped highlightOnHover verticalSpacing="sm" miw={820}>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Отель</Table.Th>
                  <Table.Th>Звёзды</Table.Th>
                  <Table.Th ta="right">Рейтинг</Table.Th>
                  <Table.Th ta="right">Цена / ночь</Table.Th>
                  <Table.Th ta="right">До центра</Table.Th>
                  <Table.Th>Статус</Table.Th>
                  <Table.Th />
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {hotels.data.items.map((h) => (
                  <Table.Tr key={h.id} style={h.is_archived ? { opacity: 0.7 } : undefined}>
                    <Table.Td fw={700}>{h.name}</Table.Td>
                    <Table.Td>
                      <Stars value={h.stars} size={14} />
                    </Table.Td>
                    <Table.Td ta="right">{formatNumber(h.rating, 1)}</Table.Td>
                    <Table.Td ta="right">{formatMoney(h.price_per_night_byn)}</Table.Td>
                    <Table.Td ta="right">{formatKm(h.distance_center_km)}</Table.Td>
                    <Table.Td>
                      <StatusBadge archived={h.is_archived} />
                    </Table.Td>
                    <Table.Td>
                      <RowActions entity="hotels" id={h.id} name={h.name} archived={h.is_archived} onEdit={() => setEditing(h)} />
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Box>
          <Group justify="space-between" mt="sm">
            <Text fz="sm" c="dimmed">
              Всего: {hotels.data.total}
            </Text>
            {hotels.data.total > PAGE_SIZE && <Pagination total={Math.ceil(hotels.data.total / PAGE_SIZE)} value={page} onChange={setPage} />}
          </Group>
        </>
      )}
      <Modal
        opened={editing !== null}
        onClose={() => setEditing(null)}
        size="lg"
        title={<Text fw={700}>{editing === 'new' ? 'Новый отель' : 'Редактирование отеля'}</Text>}
      >
        {editing !== null && <HotelForm hotel={editing === 'new' ? null : editing} onClose={() => setEditing(null)} />}
      </Modal>
    </>
  );
}
