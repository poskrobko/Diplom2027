import { useState } from 'react';
import { Box, Drawer, Group, Pagination, Select, Table, Text } from '@mantine/core';
import { useDebouncedValue } from '@mantine/hooks';
import { useKbCities, useKbCountries } from '../../api/queries/kb';
import { EmptyState, ErrorState, LoadingState } from '../../components/states';
import { formatHours, formatMoney } from '../../utils/format';
import { CityEditor } from './CityEditor';
import { KbToolbar, RowActions, StatusBadge } from './common';

const PAGE_SIZE = 20;

export function CitiesTab() {
  const [archived, setArchived] = useState(false);
  const [search, setSearch] = useState('');
  const [countryId, setCountryId] = useState<string | null>(null);
  const [page, setPage] = useState(1);
  const [editing, setEditing] = useState<number | null | 'new'>(null);
  const [debounced] = useDebouncedValue(search.trim(), 300);
  const countries = useKbCountries(true);
  const cities = useKbCities({
    include_archived: archived,
    search: debounced || undefined,
    country_id: countryId ? Number(countryId) : undefined,
    page,
    page_size: PAGE_SIZE,
  });

  const resetPage = <T,>(fn: (v: T) => void) => (v: T) => {
    setPage(1);
    fn(v);
  };

  return (
    <>
      <KbToolbar
        search={search}
        onSearch={resetPage(setSearch)}
        archived={archived}
        onArchived={resetPage(setArchived)}
        onCreate={() => setEditing('new')}
        createLabel="Добавить город"
        filters={
          <Select
            placeholder="Все страны"
            aria-label="Фильтр по стране"
            data={(countries.data ?? []).map((c) => ({ value: String(c.id), label: c.name }))}
            value={countryId}
            onChange={resetPage(setCountryId)}
            clearable
            searchable
            w={200}
          />
        }
      />
      {cities.isPending ? (
        <LoadingState variant="table" />
      ) : cities.isError ? (
        <ErrorState error={cities.error} onRetry={() => void cities.refetch()} />
      ) : cities.data.items.length === 0 ? (
        <EmptyState title="Города не найдены" description="Измените условия поиска или добавьте город." />
      ) : (
        <>
          <Box className="table-scroll">
            <Table striped highlightOnHover verticalSpacing="sm" miw={760}>
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Город</Table.Th>
                  <Table.Th>Страна</Table.Th>
                  <Table.Th ta="right">Перелёт</Table.Th>
                  <Table.Th ta="right">Расходы в день</Table.Th>
                  <Table.Th>Статус</Table.Th>
                  <Table.Th />
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {cities.data.items.map((c) => (
                  <Table.Tr key={c.id} style={c.is_archived ? { opacity: 0.7 } : undefined}>
                    <Table.Td fw={700}>{c.name}</Table.Td>
                    <Table.Td>{c.country.name}</Table.Td>
                    <Table.Td ta="right">{formatHours(c.flight_hours)}</Table.Td>
                    <Table.Td ta="right">{formatMoney(c.avg_daily_cost_byn)}</Table.Td>
                    <Table.Td>
                      <StatusBadge archived={c.is_archived} />
                    </Table.Td>
                    <Table.Td>
                      <RowActions entity="cities" id={c.id} name={c.name} archived={c.is_archived} onEdit={() => setEditing(c.id)} />
                    </Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Box>
          <Group justify="space-between" mt="sm">
            <Text fz="sm" c="dimmed">
              Всего: {cities.data.total}
            </Text>
            {cities.data.total > PAGE_SIZE && (
              <Pagination total={Math.ceil(cities.data.total / PAGE_SIZE)} value={page} onChange={setPage} />
            )}
          </Group>
        </>
      )}
      <Drawer
        opened={editing !== null}
        onClose={() => setEditing(null)}
        position="right"
        size="xl"
        title={<Text fw={700}>{editing === 'new' ? 'Новый город' : 'Редактирование города'}</Text>}
      >
        {editing !== null && (
          <CityEditor key={String(editing)} id={editing === 'new' ? null : editing} onCreated={(id) => setEditing(id || null)} />
        )}
      </Drawer>
    </>
  );
}
