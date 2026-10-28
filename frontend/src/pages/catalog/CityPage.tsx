import { useState } from 'react';
import { Button, Card, Chip, Group, Progress, SimpleGrid, Stack, Table, Tabs, Text, ThemeIcon } from '@mantine/core';
import {
  IconAdjustmentsHorizontal,
  IconBed,
  IconBuildingMonument,
  IconChartBar,
  IconCloudRain,
  IconInfoCircle,
  IconMap,
  IconMapPin,
  IconPlaneDeparture,
  IconTicket,
  IconWallet,
} from '@tabler/icons-react';
import { Link, useParams } from 'react-router';
import { useCity } from '../../api/queries/catalog';
import { useAuth } from '../../auth/AuthContext';
import { AttractionCard } from '../../components/AttractionCard';
import { HotelCard } from '../../components/HotelCard';
import { PageHeader } from '../../components/PageHeader';
import { VisaBadge } from '../../components/badges';
import { ClimateChart } from '../../components/charts/ClimateChart';
import { EmptyState, ErrorState, LoadingState } from '../../components/states';
import { criterionInfo } from '../../data/criteria';
import { formatHours, formatMoney, formatNumber } from '../../utils/format';
import { useAppConfig } from '../../config/ConfigContext';
import { CityMapPanel } from '../../features/slots';

function Fact({ icon: Icon, label, value }: { icon: typeof IconWallet; label: string; value: string }) {
  return (
    <Card withBorder shadow="none" padding="md">
      <Group gap="sm" wrap="nowrap">
        <ThemeIcon variant="light" color="tour" size={40} radius="md">
          <Icon size={22} />
        </ThemeIcon>
        <Stack gap={0}>
          <Text fz="xs" c="dimmed" fw={600}>
            {label}
          </Text>
          <Text fw={700}>{value}</Text>
        </Stack>
      </Group>
    </Card>
  );
}

export function CityPage() {
  const id = Number(useParams().id);
  const city = useCity(id);
  const { user } = useAuth();
  const [category, setCategory] = useState<string>('all');
  // Дипломная редакция (флаг catalog_map): вкладка с картой отелей и достопримечательностей.
  const mapEnabled = useAppConfig().isEnabled('catalog_map');

  if (city.isPending) return <LoadingState />;
  if (city.isError) return <ErrorState error={city.error} onRetry={() => void city.refetch()} />;
  const c = city.data;
  const categories = Array.from(new Map(c.attractions.map((a) => [a.category.code, a.category.name])).entries());
  const attractions = category === 'all' ? c.attractions : c.attractions.filter((a) => a.category.code === category);
  const hotels = [...c.hotels].sort((a, b) => b.stars - a.stars || b.rating - a.rating);

  return (
    <>
      <PageHeader
        crumbs={[
          { label: 'Каталог', to: '/catalog' },
          { label: c.country.name, to: `/catalog/countries/${c.country.id}` },
          { label: c.name },
        ]}
        title={c.name}
        subtitle={c.country.name}
        actions={
          <>
            <VisaBadge regime={c.country.visa_regime} label={c.country.visa_regime_label} />
            <Button component={Link} to={user ? '/preferences' : '/register'} leftSection={<IconAdjustmentsHorizontal size={18} />}>
              Подобрать поездку
            </Button>
          </>
        }
      />

      <SimpleGrid cols={{ base: 1, xs: 2, md: 4 }} spacing="md" mb="xl">
        <Fact icon={IconPlaneDeparture} label="Перелёт из Минска" value={formatHours(c.flight_hours)} />
        <Fact icon={IconTicket} label="Билет туда-обратно" value={`от ${formatMoney(c.flight_price_usd)}`} />
        <Fact icon={IconWallet} label="Расходы в день на взрослого" value={formatMoney(c.avg_daily_cost_usd)} />
        <Fact icon={IconMapPin} label="Координаты" value={`${formatNumber(c.latitude, 2)}, ${formatNumber(c.longitude, 2)}`} />
      </SimpleGrid>

      <Tabs defaultValue="about" keepMounted={false}>
        <Tabs.List mb="lg" style={{ flexWrap: 'wrap' }}>
          <Tabs.Tab value="about" leftSection={<IconInfoCircle size={18} />}>
            Описание
          </Tabs.Tab>
          <Tabs.Tab value="climate" leftSection={<IconCloudRain size={18} />}>
            Климат
          </Tabs.Tab>
          <Tabs.Tab value="scores" leftSection={<IconChartBar size={18} />}>
            Оценки эксперта
          </Tabs.Tab>
          <Tabs.Tab value="hotels" leftSection={<IconBed size={18} />}>
            Отели ({c.hotels.length})
          </Tabs.Tab>
          <Tabs.Tab value="attractions" leftSection={<IconBuildingMonument size={18} />}>
            Достопримечательности ({c.attractions.length})
          </Tabs.Tab>
          {mapEnabled && (
            <Tabs.Tab value="map" leftSection={<IconMap size={18} />}>
              На карте
            </Tabs.Tab>
          )}
        </Tabs.List>

        <Tabs.Panel value="about">
          <Card>
            <Text style={{ whiteSpace: 'pre-line' }} fz="lg">
              {c.description || 'Описание города пока не добавлено.'}
            </Text>
          </Card>
        </Tabs.Panel>

        <Tabs.Panel value="climate">
          {c.climate.length === 0 ? (
            <EmptyState title="Нет климатических данных" description="Эксперт ещё не заполнил климат по месяцам." />
          ) : (
            <Card>
              <ClimateChart climate={c.climate} />
            </Card>
          )}
        </Tabs.Panel>

        <Tabs.Panel value="scores">
          {c.scores.length === 0 ? (
            <EmptyState title="Оценок пока нет" description="Эксперт ещё не оценил этот город." />
          ) : (
            <Card>
              <Text c="dimmed" mb="md">
                Оценки по шкале 0–10 выставлены экспертом базы знаний и используются при ранжировании городов.
              </Text>
              <Table verticalSpacing="sm" aria-label="Экспертные оценки">
                <Table.Thead>
                  <Table.Tr>
                    <Table.Th>Критерий</Table.Th>
                    <Table.Th w="45%">Оценка</Table.Th>
                  </Table.Tr>
                </Table.Thead>
                <Table.Tbody>
                  {c.scores.map((s) => (
                    <Table.Tr key={s.criterion_code}>
                      <Table.Td>
                        <Text fw={700}>{s.criterion_name}</Text>
                        <Text fz="xs" c="dimmed">
                          {criterionInfo(s.criterion_code)?.description}
                        </Text>
                      </Table.Td>
                      <Table.Td>
                        <Group gap="sm" wrap="nowrap">
                          <Progress value={s.value * 10} color="amber" size="lg" radius="xl" style={{ flex: 1 }} aria-hidden />
                          <Text fw={700} w={56} ta="right">
                            {formatNumber(s.value, 1)} / 10
                          </Text>
                        </Group>
                      </Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            </Card>
          )}
        </Tabs.Panel>

        <Tabs.Panel value="hotels">
          {hotels.length === 0 ? (
            <EmptyState title="Отелей пока нет" description="В этом городе ещё нет отелей в базе знаний." />
          ) : (
            <SimpleGrid cols={{ base: 1, md: 2 }} spacing="lg">
              {hotels.map((h) => (
                <HotelCard key={h.id} hotel={h} />
              ))}
            </SimpleGrid>
          )}
        </Tabs.Panel>

        <Tabs.Panel value="attractions">
          {c.attractions.length === 0 ? (
            <EmptyState title="Достопримечательностей пока нет" description="Эксперт ещё не добавил места для посещения." />
          ) : (
            <Stack gap="md">
              <Chip.Group value={category} onChange={(v) => setCategory(v as string)}>
                <Group gap="xs">
                  <Chip value="all" color="tour" variant="light">
                    Все
                  </Chip>
                  {categories.map(([code, name]) => (
                    <Chip key={code} value={code} color="tour" variant="light">
                      {name}
                    </Chip>
                  ))}
                </Group>
              </Chip.Group>
              <SimpleGrid cols={{ base: 1, sm: 2, lg: 3 }} spacing="lg">
                {attractions.map((a) => (
                  <AttractionCard key={a.id} attraction={a} />
                ))}
              </SimpleGrid>
            </Stack>
          )}
        </Tabs.Panel>

        {mapEnabled && (
          <Tabs.Panel value="map">
            <CityMapPanel city={c} />
          </Tabs.Panel>
        )}
      </Tabs>
    </>
  );
}
