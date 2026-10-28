import { useMemo, useState } from 'react';
import { Badge, Box, Card, Chip, Group, Progress, SimpleGrid, Stack, Text, ThemeIcon, Timeline, Title, Tooltip } from '@mantine/core';
import { IconAlertTriangle, IconBed, IconClock, IconRoute, IconWalk } from '@tabler/icons-react';
import type { RoutePlan } from '../../api/types';
import { plural } from '../../utils/format';
import { LegendItem, LegendLine, MapView, type MapLine, type MapMarker } from '../catalog_map/MapView';
import { dayColor, dayLoadPercent, dayTitle, formatMinutes, reasonText, routeSummary, textOn, timeRange, travelLabel } from './format';

const ALGORITHMS: Record<string, string> = {
  'greedy+2opt': 'жадная вставка с улучшением порядка (2-opt)',
};

function categoryName(c: unknown): string | null {
  if (!c) return null;
  if (typeof c === 'string') return c;
  if (typeof c === 'object' && c !== null && 'name' in c) return String((c as { name: unknown }).name);
  return null;
}

/** Маршрут по дням: карта с линиями по дням, карточки дней со временем и переходами, неуместившиеся места. */
export function RouteView({ plan, hotelName }: { plan: RoutePlan; hotelName?: string | null }) {
  const [focus, setFocus] = useState<string>('all');
  const start = plan.start ?? null;

  const { markers, lines } = useMemo(() => {
    const ms: MapMarker[] = [];
    const ls: MapLine[] = [];
    if (start) {
      ms.push({ id: 'start', lat: start.lat, lon: start.lon, kind: 'hotel', label: hotelName ?? start.name ?? 'Отель — начало каждого дня' });
    }
    plan.days.forEach((d, di) => {
      if (focus !== 'all' && focus !== String(d.day)) return;
      const color = dayColor(di);
      const pts: [number, number][] = start ? [[start.lat, start.lon]] : [];
      d.items.forEach((s, si) => {
        if (s.lat === null || s.lat === undefined || s.lon === null || s.lon === undefined) return;
        pts.push([s.lat, s.lon]);
        ms.push({
          id: `d${d.day}-${s.id}`,
          lat: s.lat,
          lon: s.lon,
          kind: 'stop',
          color,
          number: si + 1,
          label: `${dayTitle(d)}: ${si + 1}. ${s.name ?? `Место № ${s.id}`}, ${timeRange(s.arrive, s.depart)}`,
        });
      });
      if (pts.length > 1) ls.push({ id: `line-${d.day}`, positions: pts, color, label: dayTitle(d) });
    });
    return { markers: ms, lines: ls };
  }, [plan, start, focus, hotelName]);

  const totalStops = plan.days.reduce((s, d) => s + d.items.length, 0);

  return (
    <Stack gap="lg">
      <Group justify="space-between" wrap="wrap" gap="sm">
        <Group gap="sm">
          <ThemeIcon variant="light" color="tour" radius="xl">
            <IconRoute size={18} />
          </ThemeIcon>
          <Text fw={700}>{routeSummary(plan)}</Text>
        </Group>
        {plan.algorithm && (
          <Tooltip label="Места распределяются по дням с учётом часов работы и времени на переходы, затем порядок внутри дня улучшается, чтобы сократить путь." multiline maw={320} withArrow>
            <Badge variant="light" color="ink" tt="none">
              Алгоритм: {ALGORITHMS[plan.algorithm] ?? plan.algorithm}
            </Badge>
          </Tooltip>
        )}
      </Group>

      {totalStops > 0 && (
        <Card padding="md">
          <Stack gap="sm">
            <Chip.Group value={focus} onChange={(v) => setFocus(v as string)}>
              <Group gap="xs">
                <Chip value="all" color="tour" variant="light" size="sm">
                  Все дни
                </Chip>
                {plan.days.map((d, i) => (
                  <Chip key={d.day} value={String(d.day)} size="sm" variant="light" color="tour" icon={<Box w={10} h={10} style={{ background: dayColor(i), borderRadius: 999 }} />}>
                    День {d.day}
                  </Chip>
                ))}
              </Group>
            </Chip.Group>
            <MapView
              markers={markers}
              lines={lines}
              height={440}
              legend={
                <>
                  <LegendItem kind="hotel" label="Отель (начало дня)" />
                  {plan.days.map((d, i) => (
                    <LegendLine key={d.day} color={dayColor(i)} label={`День ${d.day}`} />
                  ))}
                </>
              }
            />
          </Stack>
        </Card>
      )}

      <SimpleGrid cols={{ base: 1, md: 2 }} spacing="lg">
        {plan.days.map((d, di) => {
          const color = dayColor(di);
          const load = dayLoadPercent(d);
          return (
            <Card key={d.day} padding={0} style={{ overflow: 'hidden' }}>
              <Box px="md" py="sm" style={{ background: color, color: textOn(color) }}>
                <Group justify="space-between" wrap="nowrap">
                  <Text fw={800} ff="var(--font-heading)">
                    {dayTitle(d)}
                  </Text>
                  <Text fz="sm" fw={700}>
                    {d.items.length ? `${d.items.length} ${plural(d.items.length, ['место', 'места', 'мест'])}` : 'свободный день'}
                  </Text>
                </Group>
              </Box>
              <Stack gap="sm" p="md">
                <Tooltip label={`Посещения ${formatMinutes(d.visit_min)}, переходы ${formatMinutes(d.travel_min)}, свободно ${formatMinutes(d.free_min)}`} withArrow>
                  <Progress.Root size="lg" radius="xl" aria-label={`Загрузка дня ${load} %`}>
                    <Progress.Section value={(d.visit_min / Math.max(1, d.visit_min + d.travel_min + d.free_min)) * 100} color="tour" />
                    <Progress.Section value={(d.travel_min / Math.max(1, d.visit_min + d.travel_min + d.free_min)) * 100} color="amber" />
                  </Progress.Root>
                </Tooltip>
                <Group gap="md">
                  <Group gap={4}>
                    <Box w={10} h={10} style={{ background: 'var(--c-primary)', borderRadius: 2 }} />
                    <Text fz="xs" c="dimmed">
                      посещения {formatMinutes(d.visit_min)}
                    </Text>
                  </Group>
                  <Group gap={4}>
                    <Box w={10} h={10} style={{ background: 'var(--c-amber)', borderRadius: 2 }} />
                    <Text fz="xs" c="dimmed">
                      в пути {formatMinutes(d.travel_min)}
                    </Text>
                  </Group>
                  <Text fz="xs" c="dimmed">
                    свободно {formatMinutes(d.free_min)}
                  </Text>
                </Group>
                {d.items.length === 0 ? (
                  <Text fz="sm" c="dimmed">
                    На этот день мест не запланировано — можно отдохнуть или погулять без плана.
                  </Text>
                ) : (
                  <Timeline bulletSize={26} lineWidth={2} color="ink" active={-1}>
                    <Timeline.Item bullet={<IconBed size={14} />} title={<Text fz="sm" fw={700}>{hotelName ?? 'Отель'}</Text>}>
                      <Text fz="xs" c="dimmed">
                        Начало дня
                      </Text>
                    </Timeline.Item>
                    {d.items.map((s, si) => (
                      <Timeline.Item
                        key={s.id}
                        bullet={
                          <Box
                            w={26}
                            h={26}
                            style={{ borderRadius: 999, background: color, color: textOn(color), display: 'flex', alignItems: 'center', justifyContent: 'center', fontWeight: 800, fontSize: 13 }}
                          >
                            {si + 1}
                          </Box>
                        }
                        title={
                          <Group gap={6} wrap="nowrap" justify="space-between">
                            <Text fz="sm" fw={700} lineClamp={2}>
                              {s.name ?? `Место № ${s.id}`}
                            </Text>
                            <Badge variant="light" color="ink" tt="none" leftSection={<IconClock size={12} />} style={{ flexShrink: 0 }}>
                              {timeRange(s.arrive, s.depart)}
                            </Badge>
                          </Group>
                        }
                      >
                        <Group gap={6}>
                          <IconWalk size={14} color="var(--c-ink-muted)" />
                          <Text fz="xs" c="dimmed">
                            {travelLabel(s.travel_min)}
                            {s.wait_min ? ` · ожидание открытия ${formatMinutes(s.wait_min)}` : ''}
                            {categoryName(s.category) ? ` · ${categoryName(s.category)}` : ''}
                            {s.duration_min ? ` · на месте ${formatMinutes(s.duration_min)}` : ''}
                          </Text>
                        </Group>
                      </Timeline.Item>
                    ))}
                  </Timeline>
                )}
              </Stack>
            </Card>
          );
        })}
      </SimpleGrid>

      {plan.unscheduled.length > 0 && (
        <Card>
          <Group gap="sm" mb="sm">
            <IconAlertTriangle size={22} color="var(--c-danger)" />
            <Title order={3}>Не вошли в маршрут ({plan.unscheduled.length})</Title>
          </Group>
          <Stack gap={6}>
            {plan.unscheduled.map((u) => (
              <Group key={u.id} gap="sm" justify="space-between" wrap="wrap" py={4} style={{ borderBottom: '1px solid var(--c-border)' }}>
                <Text fz="sm" fw={600}>
                  {u.name ?? `Место № ${u.id}`}
                </Text>
                <Badge color={u.reason === 'closed' ? 'red' : u.reason === 'no_coordinates' ? 'ink' : 'amber'} variant="light" tt="none">
                  {u.reason_text ?? reasonText(u.reason)}
                </Badge>
              </Group>
            ))}
          </Stack>
        </Card>
      )}
    </Stack>
  );
}
