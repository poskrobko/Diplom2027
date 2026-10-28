import { useMemo, useState } from 'react';
import {
  Alert,
  Badge,
  Box,
  Button,
  Card,
  Checkbox,
  Grid,
  Group,
  Progress,
  Radio,
  SimpleGrid,
  Stack,
  Text,
  TextInput,
  ThemeIcon,
  Title,
  Tooltip,
} from '@mantine/core';
import { notifications } from '@mantine/notifications';
import {
  IconAlertTriangle,
  IconBed,
  IconBookmarkPlus,
  IconBuildingMonument,
  IconChartBar,
  IconCircleCheck,
} from '@tabler/icons-react';
import { useNavigate, useParams } from 'react-router';
import { useCityRecommendation, useRun } from '../../api/queries/recommendations';
import { useCreateSelection } from '../../api/queries/selections';
import type { HotelResult, SelectionInput } from '../../api/types';
import { CityPickTabsSlot } from '../../features/slots';
import { AttractionMeta } from '../../components/AttractionCard';
import { CostBlock } from '../../components/CostBlock';
import { HotelCard } from '../../components/HotelCard';
import { PageHeader } from '../../components/PageHeader';
import { ScoreValue } from '../../components/badges';
import { ContributionChart } from '../../components/charts/ContributionChart';
import { ActionError, EmptyState, ErrorState, LoadingState } from '../../components/states';
import { criterionName } from '../../data/criteria';
import { defaultSelectionTitle, formatPercent, scoreToPercent } from '../../utils/format';
import { profileSummary } from '../../utils/summary';

const DEFAULT_CHECKED = 5;

function HotelBreakdown({ h }: { h: HotelResult }) {
  const sorted = [...h.values].filter((v) => v.weight > 0).sort((a, b) => b.contribution - a.contribution);
  return (
    <Stack gap={4} mt={4}>
      <Text fz="xs" fw={700} c="dimmed" tt="uppercase">
        Разложение балла
      </Text>
      {sorted.map((v) => (
        <Group key={v.criterion_code} gap="sm" wrap="nowrap">
          <Text fz="sm" w={170} style={{ flexShrink: 0 }} lineClamp={1}>
            {criterionName(v.criterion_code)}
          </Text>
          <Tooltip label={`Вклад ${formatPercent(v.contribution)} из максимально возможных ${formatPercent(v.weight)}`} withArrow>
            <Progress
              value={v.weight > 0 ? (v.contribution / v.weight) * 100 : 0}
              color="tour"
              size="sm"
              radius="xl"
              style={{ flex: 1 }}
              aria-label={criterionName(v.criterion_code)}
            />
          </Tooltip>
          <Text fz="sm" w={90} ta="right" style={{ flexShrink: 0, whiteSpace: 'nowrap' }}>
            {v.display_value}
          </Text>
        </Group>
      ))}
    </Stack>
  );
}

export function CityPickPage() {
  const params = useParams();
  const runId = Number(params.runId);
  const cityId = Number(params.cityId);
  const navigate = useNavigate();
  const rec = useCityRecommendation(runId, cityId);
  const run = useRun(runId);
  const create = useCreateSelection();

  // null — пользователь ещё ничего не менял: используются значения по умолчанию (лучший отель, топ-5 мест).
  const [hotelChoice, setHotelId] = useState<string | null>(null);
  const [checkedChoice, setChecked] = useState<string[] | null>(null);
  const [titleChoice, setTitle] = useState<string | null>(null);

  const constraints = run.data?.profile.constraints;
  const cityResult = run.data?.results.find((r) => r.city.id === cityId);
  const hotels = useMemo(() => (rec.data ? [...rec.data.hotels].sort((a, b) => a.rank - b.rank) : []), [rec.data]);

  const hotelId = hotelChoice ?? (hotels[0] ? String(hotels[0].hotel.id) : null);
  const checked = checkedChoice ?? (rec.data?.attractions ?? []).slice(0, DEFAULT_CHECKED).map((a) => String(a.attraction.id));
  const defaultTitle =
    rec.data && constraints?.month && constraints.nights ? defaultSelectionTitle(rec.data.city.name, constraints.month, constraints.nights) : '';
  const title = titleChoice ?? defaultTitle;

  if (rec.isPending) return <LoadingState />;
  if (rec.isError) return <ErrorState error={rec.error} onRetry={() => void rec.refetch()} title="Не удалось выполнить подбор в городе" />;
  const data = rec.data;
  const selectedHotel = hotels.find((h) => String(h.hotel.id) === hotelId)?.hotel;

  // extra — дополнения дипломной редакции (маршрут по дням и места из него).
  const save = async (extra?: Partial<SelectionInput>) => {
    try {
      const s = await create.mutateAsync({
        run_id: runId,
        city_id: cityId,
        hotel_id: hotelId ? Number(hotelId) : null,
        attraction_ids: data.attractions.filter((a) => checked.includes(String(a.attraction.id))).map((a) => a.attraction.id),
        title: title.trim() || undefined,
        ...extra,
      });
      notifications.show({ color: 'green', title: 'Подборка сохранена', message: s.title, icon: <IconCircleCheck size={18} /> });
      navigate(`/selections/${s.id}`);
    } catch {
      /* ошибка показывается под кнопкой */
    }
  };

  return (
    <>
      <PageHeader
        crumbs={[
          { label: 'История подборов', to: '/results' },
          { label: `Подбор № ${runId}`, to: `/results/${runId}` },
          { label: data.city.name },
        ]}
        title={`Подбор в городе: ${data.city.name}`}
        subtitle={[data.city.country.name, profileSummary(run.data?.profile)].filter(Boolean).join(' · ')}
        actions={
          cityResult && (
            <Card withBorder shadow="none" padding="sm">
              <Group gap="sm">
                <Text fz="sm" c="dimmed">
                  Город: {cityResult.rank} место
                </Text>
                <ScoreValue score={cityResult.score} size="sm" />
              </Group>
            </Card>
          )
        }
      />

      <CityPickTabsSlot
        route={{
          runId,
          cityId,
          hotelId: hotelId ? Number(hotelId) : null,
          hotelName: selectedHotel?.name ?? null,
          start:
            selectedHotel && selectedHotel.latitude !== null && selectedHotel.longitude !== null
              ? { lat: selectedHotel.latitude, lon: selectedHotel.longitude }
              : null,
          checkedIds: data.attractions.filter((a) => checked.includes(String(a.attraction.id))).map((a) => a.attraction.id),
          attractions: data.attractions.map((a) => a.attraction),
          nights: constraints?.nights,
          onSave: (extra) => save(extra),
          saving: create.isPending,
          saveError: create.error,
        }}
        base={
          <Stack gap="xl">
            {data.warnings.map((w) => (
              <Alert key={w} color="amber" variant="light" icon={<IconAlertTriangle size={20} />}>
                {w}
              </Alert>
            ))}

            <Grid gap="lg">
              <Grid.Col span={{ base: 12, md: 8 }}>
                <Stack gap="md">
                  <Group gap="sm">
                    <IconBed size={24} color="var(--c-primary-strong)" />
                    <Title order={2}>Рейтинг отелей</Title>
                  </Group>
                  {hotels.length === 0 ? (
                    <EmptyState title="Подходящих отелей нет" description="В городе нет отелей, удовлетворяющих минимальной звёздности." />
                  ) : (
                    <Radio.Group value={hotelId} onChange={setHotelId} name="hotel" aria-label="Выбор отеля">
                      <Stack gap="md">
                        {hotels.map((h) => {
                          const selected = hotelId === String(h.hotel.id);
                          return (
                            <HotelCard
                              key={h.hotel.id}
                              hotel={h.hotel}
                              className={h.rank === 1 ? 'best-card' : undefined}
                              highlightAmenities={run.data?.profile.hotel?.amenities}
                              extra={
                                <Stack gap={6} align="flex-end" style={{ flexShrink: 0 }}>
                                  <Group gap={6}>
                                    <span className="rank-circle" data-best={h.rank === 1 || undefined} style={{ minWidth: 36, height: 36, fontSize: 15 }}>
                                      {h.rank}
                                    </span>
                                    <ScoreValue score={h.score} size="sm" />
                                  </Group>
                                  <Radio value={String(h.hotel.id)} label={selected ? 'Выбран' : 'Выбрать'} color="tour" />
                                </Stack>
                              }
                              footer={<HotelBreakdown h={h} />}
                            />
                          );
                        })}
                      </Stack>
                    </Radio.Group>
                  )}
                </Stack>
              </Grid.Col>
              <Grid.Col span={{ base: 12, md: 4 }}>
                <Box pos="sticky" top={88}>
                  <Stack gap="md">
                    <CostBlock cost={data.estimated_cost} />
                    <Card>
                      <Stack gap="sm">
                        <Group gap="sm">
                          <IconBookmarkPlus size={22} color="var(--c-primary-strong)" />
                          <Title order={3}>Подборка</Title>
                        </Group>
                        <TextInput label="Название" value={title} onChange={(e) => setTitle(e.currentTarget.value)} maxLength={150} />
                        <Text fz="sm">
                          Отель:{' '}
                          <b>{hotels.find((h) => String(h.hotel.id) === hotelId)?.hotel.name ?? 'не выбран'}</b>
                        </Text>
                        <Text fz="sm">
                          Достопримечательностей выбрано: <b>{checked.length}</b>
                        </Text>
                        <ActionError error={create.error} />
                        <Button size="md" leftSection={<IconBookmarkPlus size={18} />} onClick={() => void save()} loading={create.isPending}>
                          Сохранить подборку
                        </Button>
                      </Stack>
                    </Card>
                  </Stack>
                </Box>
              </Grid.Col>
            </Grid>

            {hotels.length > 1 && (
              <Card>
                <Group gap="sm" mb="sm">
                  <IconChartBar size={22} color="var(--c-primary-strong)" />
                  <Title order={3}>Сравнение отелей по вкладам критериев</Title>
                </Group>
                <ContributionChart
                  items={hotels.slice(0, 10).map((h) => ({ key: h.hotel.id, label: h.hotel.name, values: h.values }))}
                  criteria={data.hotel_criteria}
                />
              </Card>
            )}

            <Stack gap="md">
              <Group gap="sm">
                <IconBuildingMonument size={24} color="var(--c-primary-strong)" />
                <Title order={2}>Что посмотреть</Title>
              </Group>
              <Text c="dimmed">
                Десять мест, лучше всего соответствующих вашим интересам. Отметьте те, что хотите включить в подборку.
              </Text>
              {data.attractions.length === 0 ? (
                <EmptyState title="Достопримечательностей нет" description="В базе знаний для этого города пока нет мест для посещения." />
              ) : (
                <Checkbox.Group value={checked} onChange={setChecked} aria-label="Выбор достопримечательностей">
                  <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="md">
                    {data.attractions.map((a, i) => {
                      const id = String(a.attraction.id);
                      const on = checked.includes(id);
                      return (
                        <Card
                          key={id}
                          withBorder
                          style={on ? { borderColor: 'var(--c-primary)', boxShadow: '0 0 0 1px var(--c-primary)' } : undefined}
                        >
                          <Group align="flex-start" wrap="nowrap" gap="md">
                            <Checkbox value={id} color="tour" mt={4} aria-label={`Включить «${a.attraction.name}»`} />
                            <Stack gap={6} style={{ flex: 1, minWidth: 0 }}>
                              <Group justify="space-between" wrap="nowrap" align="flex-start">
                                <Stack gap={2} style={{ minWidth: 0 }}>
                                  <Text fz="xs" c="dimmed" fw={700}>
                                    {i + 1}. {a.attraction.category.name}
                                  </Text>
                                  <Title order={4}>{a.attraction.name}</Title>
                                </Stack>
                                <Tooltip label="Оценка соответствия интересам" withArrow>
                                  <Badge variant="light" color="amber" size="lg" tt="none" style={{ flexShrink: 0 }}>
                                    {scoreToPercent(a.score)} / 100
                                  </Badge>
                                </Tooltip>
                              </Group>
                              <Text fz="sm" c="dimmed" lineClamp={3}>
                                {a.attraction.description}
                              </Text>
                              <AttractionMeta a={a.attraction} />
                              <Group gap="xs">
                                {a.category_match && (
                                  <Badge variant="light" color="green" tt="none" leftSection={<IconCircleCheck size={12} />}>
                                    Совпадает с вашими интересами
                                  </Badge>
                                )}
                                {a.similarity !== null && a.similarity !== undefined && (
                                  <Badge variant="default" tt="none">
                                    Смысловая близость {formatPercent(a.similarity)}
                                  </Badge>
                                )}
                              </Group>
                            </Stack>
                          </Group>
                        </Card>
                      );
                    })}
                  </SimpleGrid>
                </Checkbox.Group>
              )}
            </Stack>
            <Group justify="flex-end">
              <ThemeIcon variant="transparent" c="dimmed" size="sm">
                <IconBookmarkPlus size={16} />
              </ThemeIcon>
              <Button leftSection={<IconBookmarkPlus size={18} />} onClick={() => void save()} loading={create.isPending}>
                Сохранить подборку
              </Button>
            </Group>
          </Stack>
        }
      />
    </>
  );
}
