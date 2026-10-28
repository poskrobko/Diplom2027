import { Alert, Anchor, Box, Button, Card, Group, SimpleGrid, Stack, Table, Text, Title } from '@mantine/core';
import { IconBookmarks, IconCrown, IconInfoCircle, IconScale } from '@tabler/icons-react';
import { useQuery } from '@tanstack/react-query';
import { Link, useSearchParams } from 'react-router';
import { api } from '../../api/client';
import type { CompareResponse, Selection } from '../../api/types';
import { SERIES } from '../../components/charts/palette';
import { PageHeader } from '../../components/PageHeader';
import { EmptyState, ErrorState, LoadingState } from '../../components/states';
import { formatMoney, formatNights, monthName, scoreToPercent } from '../../utils/format';
import { WeightsRadar } from '../multi_profiles/WeightsRadar';
import { radarSeriesValues } from './radar';

function parseIds(raw: string | null): number[] {
  return Array.from(new Set((raw ?? '').split(',').map((s) => Number(s.trim())).filter((n) => Number.isInteger(n) && n > 0))).slice(0, 3);
}

interface Row {
  key: string;
  name: string;
  hint?: string;
  cells: Record<string, string>;
  best: string | null;
}

/** Лучший по числовому значению (для строк, которые клиент собирает сам). */
function bestOf(values: Record<string, number | null>, direction: 'min' | 'max'): string | null {
  const entries = Object.entries(values).filter((e): e is [string, number] => typeof e[1] === 'number');
  if (entries.length < 2) return null;
  const sorted = [...entries].sort((a, b) => (direction === 'min' ? a[1] - b[1] : b[1] - a[1]));
  return sorted[0][1] === sorted[1][1] ? null : sorted[0][0];
}

function summaryRows(selections: Selection[]): Row[] {
  const by = <T,>(f: (s: Selection) => T) => Object.fromEntries(selections.map((s) => [String(s.id), f(s)]));
  const cost = by((s) => s.estimated_cost?.total ?? null);
  const city = by((s) => s.city_score);
  const hotel = by((s) => s.hotel_score);
  return [
    { key: 'period', name: 'Период', cells: by((s) => `${monthName(s.month, 'nominative', true)}, ${formatNights(s.nights)}`), best: null },
    { key: 'hotel_name', name: 'Отель', cells: by((s) => (s.hotel ? `${s.hotel.name}, ${s.hotel.stars}★` : 'не выбран')), best: null },
    { key: 'places', name: 'Мест в программе', cells: by((s) => String(s.attractions.length)), best: bestOf(by((s) => s.attractions.length), 'max') },
    { key: 'cost', name: 'Стоимость поездки', hint: 'оценка на группу', cells: by((s) => formatMoney(s.estimated_cost?.total)), best: bestOf(cost, 'min') },
    { key: 'city_score', name: 'Соответствие города', hint: 'из 100', cells: by((s) => (s.city_score === null ? '—' : String(scoreToPercent(s.city_score)))), best: bestOf(city, 'max') },
    { key: 'hotel_score', name: 'Соответствие отеля', hint: 'из 100', cells: by((s) => (s.hotel_score === null ? '—' : String(scoreToPercent(s.hotel_score)))), best: bestOf(hotel, 'max') },
  ];
}

/** Сравнение 2–3 подборок (флаг selection_compare). */
export function ComparePage() {
  const [params] = useSearchParams();
  const ids = parseIds(params.get('ids'));
  const q = useQuery({
    queryKey: ['selections', 'compare', ids],
    queryFn: () => api.get<CompareResponse>('/selections/compare', { ids: ids.join(',') }),
    enabled: ids.length >= 2,
  });

  const header = (
    <PageHeader
      crumbs={[{ label: 'Мои подборки', to: '/selections' }, { label: 'Сравнение' }]}
      title="Сравнение подборок"
      subtitle="Значения критериев городов из соответствующих подборов. Лучшее значение в строке выделено."
    />
  );

  if (ids.length < 2) {
    return (
      <>
        {header}
        <EmptyState
          icon={<IconScale size={34} />}
          title="Выберите две или три подборки"
          description="В разделе «Мои подборки» отметьте «Сравнить» у нужных карточек."
          action={
            <Button component={Link} to="/selections" leftSection={<IconBookmarks size={18} />}>
              К подборкам
            </Button>
          }
        />
      </>
    );
  }
  if (q.isPending) return <>{header}<LoadingState /></>;
  if (q.isError) return <>{header}<ErrorState error={q.error} onRetry={() => void q.refetch()} /></>;

  const { selections, criteria } = q.data;
  const colorOf = (id: string) => SERIES[selections.findIndex((s) => String(s.id) === id) % SERIES.length];
  const rows: Row[] = [
    // Стоимость уже есть среди критериев (trip_cost) — вторую строку с другой оценкой не показываем.
    ...summaryRows(selections).filter((r) => r.key !== 'cost' || !criteria.some((c) => c.code === 'trip_cost')),
    ...criteria.map((c) => ({
      key: c.code,
      name: c.name,
      cells: Object.fromEntries(selections.map((s) => [String(s.id), c.values[String(s.id)]?.display ?? '—'])),
      best: c.best,
    })),
  ];
  const wins = Object.fromEntries(selections.map((s) => [String(s.id), rows.filter((r) => r.best === String(s.id)).length]));
  const radarCodes = criteria.filter((c) => selections.some((s) => typeof c.values[String(s.id)]?.raw === 'number')).map((c) => c.code);
  const radarValues = radarSeriesValues(criteria, selections.map((s) => String(s.id)));

  return (
    <>
      {header}
      <Stack gap="xl">
        <SimpleGrid cols={{ base: 1, sm: selections.length }} spacing="lg">
          {selections.map((s) => (
            <Card key={s.id} style={{ borderTop: `6px solid ${colorOf(String(s.id))}` }}>
              <Stack gap={4}>
                <Text fz="xs" fw={700} tt="uppercase" c="var(--c-primary-strong)">
                  {s.city.name}, {s.city.country.name}
                </Text>
                <Anchor component={Link} to={`/selections/${s.id}`} fw={700} fz="lg" c="var(--c-ink)">
                  {s.title}
                </Anchor>
                <Group gap={6}>
                  <IconCrown size={16} color="#B57500" />
                  <Text fz="sm">
                    Лучшее значение в {wins[String(s.id)]} {wins[String(s.id)] === 1 ? 'строке' : 'строках'}
                  </Text>
                </Group>
              </Stack>
            </Card>
          ))}
        </SimpleGrid>

        <Card>
          <Stack gap="sm">
            <Title order={2} fz={22}>
              Таблица сравнения
            </Title>
            <Box className="table-scroll">
              <Table verticalSpacing="sm" miw={520 + selections.length * 120} aria-label="Сравнение подборок по критериям">
                <Table.Thead>
                  <Table.Tr>
                    <Table.Th>Показатель</Table.Th>
                    {selections.map((s) => (
                      <Table.Th key={s.id}>
                        <Group gap={6} wrap="nowrap">
                          <Box w={10} h={10} style={{ background: colorOf(String(s.id)), borderRadius: 999 }} />
                          {s.city.name}
                        </Group>
                      </Table.Th>
                    ))}
                  </Table.Tr>
                </Table.Thead>
                <Table.Tbody>
                  {rows.map((r) => (
                    <Table.Tr key={r.key}>
                      <Table.Td>
                        <Text fw={700} fz="sm">
                          {r.name}
                        </Text>
                        {r.hint && (
                          <Text fz="xs" c="dimmed">
                            {r.hint}
                          </Text>
                        )}
                      </Table.Td>
                      {selections.map((s) => {
                        const id = String(s.id);
                        const best = r.best === id;
                        return (
                          <Table.Td key={id} style={best ? { background: 'rgba(245, 221, 97, .45)', fontWeight: 800 } : undefined}>
                            <Group gap={4} wrap="nowrap">
                              {best && <IconCrown size={14} color="#B57500" aria-label="Лучшее значение" />}
                              <Text fz="sm" fw={best ? 800 : 400}>
                                {r.cells[id]}
                              </Text>
                            </Group>
                          </Table.Td>
                        );
                      })}
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            </Box>
            <Group gap={6}>
              <IconInfoCircle size={16} color="var(--c-ink-muted)" />
              <Text fz="xs" c="dimmed">
                Значения рассчитаны для условий каждой подборки (месяц, состав группы), поэтому стоимость и климат могут
                отличаться от каталога.
              </Text>
            </Group>
          </Stack>
        </Card>

        {radarCodes.length >= 3 && (
          <Card>
            <Stack gap="sm">
              <Title order={2} fz={22}>
                Профиль городов
              </Title>
              <Text fz="sm" c="dimmed">
                Чем дальше от центра, тем лучше значение критерия: лучшая из сравниваемых подборок — на краю диаграммы. Для стоимости и
                перелёта лучше меньшее значение.
              </Text>
              <WeightsRadar
                height={360}
                max={1}
                codes={radarCodes}
                series={selections.map((s) => ({
                  key: String(s.id),
                  name: s.city.name,
                  color: colorOf(String(s.id)),
                  values: radarValues[String(s.id)] ?? {},
                }))}
              />
              <Group gap="md" justify="center">
                {selections.map((s) => (
                  <Group key={s.id} gap={6}>
                    <Box w={12} h={12} style={{ background: colorOf(String(s.id)), borderRadius: 3 }} />
                    <Text fz="sm">{s.title}</Text>
                  </Group>
                ))}
              </Group>
            </Stack>
          </Card>
        )}
        {selections.length < ids.length && (
          <Alert color="amber" variant="light">
            Часть подборок не найдена — показаны только доступные.
          </Alert>
        )}
      </Stack>
    </>
  );
}
