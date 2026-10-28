import { useMemo, useState } from 'react';
import {
  Accordion,
  Alert,
  Badge,
  Box,
  Button,
  Card,
  Grid,
  Group,
  Loader,
  SegmentedControl,
  Select,
  Slider,
  Stack,
  Table,
  Text,
  ThemeIcon,
  Title,
  Tooltip as MTooltip,
} from '@mantine/core';
import { useDebouncedValue } from '@mantine/hooks';
import {
  IconAdjustments,
  IconArrowDown,
  IconArrowUp,
  IconChartLine,
  IconHelpCircle,
  IconRefresh,
  IconShieldCheck,
  IconAlertTriangle,
  IconTornado,
  IconTrophy,
} from '@tabler/icons-react';
import { CartesianGrid, Legend, Line, LineChart, ReferenceArea, ReferenceLine, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { useParams } from 'react-router';
import { useRun } from '../../api/queries/recommendations';
import type { RecommendationRun, RunDiplomaExtras, SensitivityCriterion, SensitivityResult } from '../../api/types';
import { PageHeader } from '../../components/PageHeader';
import { SERIES } from '../../components/charts/palette';
import { ErrorState, LoadingState } from '../../components/states';
import { useAppConfig } from '../../config/ConfigContext';
import { criterionName, WEIGHT_LABELS } from '../../data/criteria';
import { formatNumber, formatPercent, scoreToPercent } from '../../utils/format';
import { profileSummary } from '../../utils/summary';
import { methodName } from '../methods/agreement';
import { cityNamesOf, useSensitivity, useWhatIf } from './api';
import { intervalText, marginColor, MARGIN_OK, stabilityVerdict } from './verdict';
import { initialWhatIfWeights, rankDelta, sameWeights } from './weights';

type Run = RecommendationRun & RunDiplomaExtras;

// ---------- «Торнадо» ----------
function TornadoRow({ c, leader, cityName }: { c: SensitivityCriterion; leader: string; cityName: (id: number) => string }) {
  const color = marginColor(c.margin);
  const low = Math.max(0, Math.min(1, c.low));
  const high = Math.max(low, Math.min(1, c.high));
  return (
    <MTooltip label={intervalText(c, leader, cityName)} multiline maw={360} withArrow position="top">
      <Box style={{ display: 'grid', gridTemplateColumns: 'minmax(120px, 210px) 1fr 76px', alignItems: 'center', gap: 12 }} py={6}>
        <Text fz="sm" fw={700} lineClamp={2}>
          {c.name ?? criterionName(c.code)}
        </Text>
        <Box pos="relative" h={26} style={{ background: '#F6EBCF', borderRadius: 6 }} aria-label={intervalText(c, leader, cityName)} role="img">
          {[0.25, 0.5, 0.75].map((t) => (
            <Box key={t} pos="absolute" top={0} bottom={0} left={`${t * 100}%`} w={1} style={{ background: '#EAD9AE' }} />
          ))}
          <Box
            pos="absolute"
            top={4}
            bottom={4}
            left={`${low * 100}%`}
            w={`${Math.max(0.6, (high - low) * 100)}%`}
            style={{ background: color, borderRadius: 4, opacity: 0.85 }}
          />
          <Box
            pos="absolute"
            top={-3}
            bottom={-3}
            left={`calc(${Math.max(0, Math.min(1, c.weight)) * 100}% - 2px)`}
            w={4}
            style={{ background: '#2E1F14', borderRadius: 2 }}
          />
        </Box>
        <Text fz="xs" c={c.margin < MARGIN_OK ? 'var(--c-danger)' : 'dimmed'} fw={700} ta="right">
          ±{formatNumber(Math.max(0, c.margin) * 100, 1)} п.п.
        </Text>
      </Box>
    </MTooltip>
  );
}

function Tornado({ data, leader, cityName }: { data: SensitivityResult; leader: string; cityName: (id: number) => string }) {
  const rows = [...data.criteria].filter((c) => c.weight > 0).sort((a, b) => a.margin - b.margin);
  return (
    <Stack gap={0}>
      {rows.map((c) => (
        <TornadoRow key={c.code} c={c} leader={leader} cityName={cityName} />
      ))}
      <Box style={{ display: 'grid', gridTemplateColumns: 'minmax(120px, 210px) 1fr 76px', gap: 12 }} mt={2}>
        <span />
        <Group justify="space-between">
          {[0, 25, 50, 75, 100].map((t) => (
            <Text key={t} fz={11} c="dimmed">
              {t} %
            </Text>
          ))}
        </Group>
        <Text fz={11} c="dimmed" ta="right">
          запас
        </Text>
      </Box>
      <Group gap="md" mt="sm">
        <Group gap={6}>
          <Box w={22} h={10} style={{ background: '#2F7D4F', borderRadius: 3 }} />
          <Text fz="xs" c="dimmed">
            широкий запас
          </Text>
        </Group>
        <Group gap={6}>
          <Box w={22} h={10} style={{ background: '#FAA300', borderRadius: 3 }} />
          <Text fz="xs" c="dimmed">
            средний
          </Text>
        </Group>
        <Group gap={6}>
          <Box w={22} h={10} style={{ background: '#B3261E', borderRadius: 3 }} />
          <Text fz="xs" c="dimmed">
            меньше 5 п.п. — чувствительно
          </Text>
        </Group>
        <Group gap={6}>
          <Box w={4} h={16} style={{ background: '#2E1F14', borderRadius: 2 }} />
          <Text fz="xs" c="dimmed">
            текущий вес
          </Text>
        </Group>
      </Group>
    </Stack>
  );
}

// ---------- Графики баллов ----------
function Curves({ data, cityName }: { data: SensitivityResult; cityName: (id: number) => string }) {
  const available = data.criteria.filter((c) => (data.curves[c.code]?.length ?? 0) > 0);
  const [code, setCode] = useState<string | null>(() => [...available].sort((a, b) => a.margin - b.margin)[0]?.code ?? null);
  const crit = available.find((c) => c.code === code);
  const points = code ? (data.curves[code] ?? []) : [];
  const ids = Array.from(new Set(points.flatMap((p) => Object.keys(p.scores))));
  const rows = points.map((p) => ({ w: Math.round(p.w * 100), ...Object.fromEntries(ids.map((id) => [id, Math.round((p.scores[id] ?? 0) * 1000) / 10])) }));
  if (available.length === 0) return <Text c="dimmed">Нет данных для графиков.</Text>;
  return (
    <Stack gap="sm">
      <Select
        label="Критерий"
        data={available.map((c) => ({ value: c.code, label: c.name ?? criterionName(c.code) }))}
        value={code}
        onChange={setCode}
        allowDeselect={false}
        maw={360}
      />
      {crit && (
        <Text fz="sm" c="dimmed">
          По горизонтали — вес критерия «{crit.name ?? criterionName(crit.code)}» (остальные пересчитываются пропорционально), по
          вертикали — балл города. Зелёная зона — где лидер не меняется, пунктир — текущий вес.
        </Text>
      )}
      <Box h={320}>
        <ResponsiveContainer width="100%" height="100%">
          <LineChart data={rows} margin={{ top: 8, right: 16, left: 0, bottom: 8 }}>
            <CartesianGrid stroke="#EAD9AE" />
            <XAxis dataKey="w" type="number" domain={[0, 100]} unit=" %" tick={{ fill: '#6B5646', fontSize: 12 }} />
            <YAxis domain={[0, 100]} tick={{ fill: '#6B5646', fontSize: 12 }} width={40} />
            {crit && <ReferenceArea x1={Math.round(crit.low * 100)} x2={Math.round(crit.high * 100)} fill="#2F7D4F" fillOpacity={0.1} />}
            {crit && <ReferenceLine x={Math.round(crit.weight * 100)} stroke="#2E1F14" strokeDasharray="5 4" label={{ value: 'сейчас', position: 'top', fill: '#2E1F14', fontSize: 12 }} />}
            <Tooltip
              formatter={(v, name) => [`${String(v).replace('.', ',')} из 100`, cityName(Number(name))]}
              labelFormatter={(w) => `Вес ${w} %`}
            />
            <Legend formatter={(v) => cityName(Number(v))} />
            {ids.map((id, i) => (
              <Line key={id} dataKey={id} name={id} stroke={SERIES[i % SERIES.length]} strokeWidth={2.5} dot={false} isAnimationActive={false} />
            ))}
          </LineChart>
        </ResponsiveContainer>
      </Box>
    </Stack>
  );
}

// ---------- «Что если» ----------
function WhatIf({ run, method }: { run: Run; method: string }) {
  const base = useMemo(() => initialWhatIfWeights(run.criteria, run.profile.weights), [run]);
  const [weights, setWeights] = useState<Record<string, number>>(base);
  const [debounced] = useDebouncedValue(weights, 350);
  const changed = !sameWeights(debounced, base);
  const q = useWhatIf(run.run_id, method, changed ? debounced : null);

  const baseRanks = useMemo(() => {
    const m = run.methods?.find((x) => x.code === method);
    const list = m ? m.results.map((r) => [r.city_id, r.rank] as const) : run.results.map((r) => [r.city.id, r.rank] as const);
    return new Map(list);
  }, [run, method]);
  const baseLeader = [...baseRanks.entries()].find(([, rank]) => rank === 1)?.[0];
  const nameOf = (id: number) => run.results.find((r) => r.city.id === id)?.city.name ?? `Город № ${id}`;

  const results = changed && q.data ? [...q.data.results].sort((a, b) => a.rank - b.rank) : null;
  const newLeader = results?.[0]?.city.id;
  const allZero = Object.values(weights).every((v) => v === 0);

  return (
    <Grid gap="lg">
      <Grid.Col span={{ base: 12, md: 5 }}>
        <Stack gap="xs">
          <Text fz="sm" c="dimmed">
            Двигайте ползунки — рейтинг пересчитается сразу по тем же данным (сам профиль не меняется).
          </Text>
          {run.criteria.map((c) => (
            <Box key={c.code}>
              <Group justify="space-between" gap="xs">
                <Text fz="sm" fw={700}>
                  {c.name}
                </Text>
                <Text fz="xs" c={weights[c.code] === base[c.code] ? 'dimmed' : 'var(--c-primary-strong)'} fw={700}>
                  {weights[c.code]} — {WEIGHT_LABELS[weights[c.code]] ?? ''}
                </Text>
              </Group>
              <Slider
                min={0}
                max={5}
                step={1}
                color="tour"
                value={weights[c.code] ?? 0}
                onChange={(v) => setWeights((w) => ({ ...w, [c.code]: v }))}
                marks={[0, 1, 2, 3, 4, 5].map((v) => ({ value: v }))}
                label={null}
                thumbLabel={`Важность: ${c.name}`}
                mb={6}
              />
            </Box>
          ))}
          <Group>
            <Button variant="subtle" leftSection={<IconRefresh size={16} />} onClick={() => setWeights(base)} disabled={sameWeights(weights, base)}>
              Вернуть исходные веса
            </Button>
          </Group>
        </Stack>
      </Grid.Col>
      <Grid.Col span={{ base: 12, md: 7 }}>
        <Stack gap="sm">
          {allZero ? (
            <Alert color="amber" variant="light">
              Задайте хотя бы одному критерию важность больше нуля.
            </Alert>
          ) : !changed ? (
            <Alert color="ink" variant="light" icon={<IconAdjustments size={18} />}>
              Сейчас веса совпадают с вашим профилем. Измените любой ползунок, чтобы увидеть, как поменяется рейтинг.
            </Alert>
          ) : q.isError ? (
            <ErrorState error={q.error} onRetry={() => void q.refetch()} title="Пересчёт не выполнен" />
          ) : results && newLeader !== undefined && baseLeader !== undefined ? (
            newLeader === baseLeader ? (
              <Alert color="green" variant="light" icon={<IconShieldCheck size={18} />} title={`Лидер прежний: ${nameOf(newLeader)}`}>
                Даже с такими весами рекомендация не меняется.
              </Alert>
            ) : (
              <Alert color="amber" variant="light" icon={<IconTrophy size={18} />} title={`Новый лидер: ${nameOf(newLeader)}`}>
                При ваших весах первое место занимал {nameOf(baseLeader)}.
              </Alert>
            )
          ) : null}
          <Card withBorder shadow="none" padding="sm" pos="relative">
            {q.isFetching && (
              <Group gap={6} pos="absolute" top={10} right={12}>
                <Loader size="xs" />
                <Text fz="xs" c="dimmed">
                  Пересчёт…
                </Text>
              </Group>
            )}
            <Table verticalSpacing={6} aria-label="Рейтинг при изменённых весах">
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Место</Table.Th>
                  <Table.Th>Город</Table.Th>
                  <Table.Th ta="right">Балл</Table.Th>
                  <Table.Th ta="right">Изменение</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {(results ?? run.results.map((r) => ({ ...r, rank: baseRanks.get(r.city.id) ?? r.rank })).sort((a, b) => a.rank - b.rank))
                  .slice(0, 10)
                  .map((r) => {
                    const d = results ? rankDelta(baseRanks.get(r.city.id), r.rank) : 0;
                    return (
                      <Table.Tr key={r.city.id} style={r.rank === 1 ? { background: 'rgba(245, 221, 97, .35)' } : undefined}>
                        <Table.Td fw={800}>{r.rank}</Table.Td>
                        <Table.Td fw={600}>{r.city.name}</Table.Td>
                        <Table.Td ta="right">{results ? scoreToPercent(r.score) : '—'}</Table.Td>
                        <Table.Td ta="right">
                          {d > 0 ? (
                            <Badge color="green" variant="light" tt="none" leftSection={<IconArrowUp size={12} />}>
                              +{d}
                            </Badge>
                          ) : d < 0 ? (
                            <Badge color="red" variant="light" tt="none" leftSection={<IconArrowDown size={12} />}>
                              {d}
                            </Badge>
                          ) : (
                            <Text fz="xs" c="dimmed">
                              без изменений
                            </Text>
                          )}
                        </Table.Td>
                      </Table.Tr>
                    );
                  })}
              </Table.Tbody>
            </Table>
          </Card>
        </Stack>
      </Grid.Col>
    </Grid>
  );
}

function SensitivityHelp() {
  return (
    <Accordion variant="contained" radius="lg">
      <Accordion.Item value="help">
        <Accordion.Control icon={<IconHelpCircle size={20} color="var(--c-primary-strong)" />}>
          <Text fw={700}>Что показывает анализ чувствительности</Text>
        </Accordion.Control>
        <Accordion.Panel>
          <Text mb="xs">
            Важность критериев — это ваша оценка, и она могла быть чуть другой. Анализ проверяет: если сделать критерий
            важнее или менее важным (остальные пересчитываются пропорционально), останется ли лидер прежним?
          </Text>
          <Text fz="sm" c="dimmed">
            Полоса на диаграмме «торнадо» — диапазон веса, в котором лидер не меняется. Чёрная черта — текущий вес. Если черта
            близко к краю полосы (запас меньше 5 процентных пунктов), рекомендация чувствительна к этому критерию — стоит ещё раз
            подумать, насколько он для вас важен. Индекс устойчивости — доля критериев с достаточным запасом.
          </Text>
        </Accordion.Panel>
      </Accordion.Item>
    </Accordion>
  );
}

/** Страница анализа чувствительности (флаг sensitivity). */
export function SensitivityPage() {
  const runId = Number(useParams().runId);
  const run = useRun(runId);
  const { isEnabled } = useAppConfig();
  const methods = ['topsis', ...(['saw', 'vikor'] as const).filter((m) => isEnabled(m))];
  const [method, setMethod] = useState('topsis');
  const sens = useSensitivity(runId, method);

  if (run.isPending) return <LoadingState />;
  if (run.isError) return <ErrorState error={run.error} onRetry={() => void run.refetch()} />;
  const r = run.data as Run;
  const runNames = new Map(r.results.map((x) => [x.city.id, x.city.name]));
  const names = cityNamesOf(sens.data);
  const cityName = (id: number) => names.get(id) ?? runNames.get(id) ?? `Город № ${id}`;

  return (
    <>
      <PageHeader
        crumbs={[
          { label: 'История подборов', to: '/results' },
          { label: `Подбор № ${runId}`, to: `/results/${runId}` },
          { label: 'Анализ чувствительности' },
        ]}
        title="Анализ чувствительности"
        subtitle={`Насколько рекомендация зависит от важности критериев · ${profileSummary(r.profile)}`}
        actions={
          methods.length > 1 ? (
            <SegmentedControl color="tour" value={method} onChange={setMethod} data={methods.map((m) => ({ value: m, label: methodName(m) }))} />
          ) : undefined
        }
      />
      <Stack gap="xl">
        <SensitivityHelp />
        {r.results.length < 2 ? (
          <Alert color="ink" variant="light">
            Для анализа нужно хотя бы два города в рейтинге.
          </Alert>
        ) : sens.isPending ? (
          <LoadingState />
        ) : sens.isError ? (
          <ErrorState error={sens.error} onRetry={() => void sens.refetch()} title="Не удалось выполнить анализ" />
        ) : (
          <SensitivityBody data={sens.data} cityName={cityName} />
        )}
        <Card>
          <Stack gap="md">
            <Group gap="sm">
              <IconAdjustments size={22} color="var(--c-primary-strong)" />
              <Title order={2} fz={22}>
                Что если изменить важность?
              </Title>
            </Group>
            <WhatIf key={method} run={r} method={method} />
          </Stack>
        </Card>
      </Stack>
    </>
  );
}

function SensitivityBody({ data, cityName }: { data: SensitivityResult; cityName: (id: number) => string }) {
  const leader = cityName(data.leader);
  const verdict = stabilityVerdict(data.criteria, data.stability, leader, (code) => data.criteria.find((c) => c.code === code)?.name ?? criterionName(code));
  return (
    <>
      <Card style={{ background: verdict.stable ? '#F1F8F3' : '#FFF8E8' }}>
        <Group gap="md" wrap="nowrap" align="flex-start">
          <ThemeIcon size={48} radius="xl" color={verdict.stable ? 'green' : 'amber'} variant="filled">
            {verdict.stable ? <IconShieldCheck size={26} /> : <IconAlertTriangle size={26} />}
          </ThemeIcon>
          <Stack gap={4} style={{ flex: 1 }}>
            <Group gap="sm">
              <Title order={2} fz={22}>
                {verdict.title}
              </Title>
              <Badge size="lg" color={verdict.stable ? 'green' : 'amber'} variant="light" tt="none">
                Индекс устойчивости {formatPercent(data.stability)}
              </Badge>
            </Group>
            <Text>
              Лидер по методу {methodName(data.method)} — <b>{leader}</b>. {verdict.text}
            </Text>
          </Stack>
        </Group>
      </Card>
      <Card>
        <Stack gap="sm">
          <Group gap="sm">
            <IconTornado size={22} color="var(--c-primary-strong)" />
            <Title order={2} fz={22}>
              Интервалы устойчивости
            </Title>
          </Group>
          <Text fz="sm" c="dimmed">
            Сверху — критерии, к которым рекомендация чувствительнее всего. Наведите на строку, чтобы прочитать вывод словами.
          </Text>
          <Tornado data={data} leader={leader} cityName={cityName} />
        </Stack>
      </Card>
      <Card>
        <Stack gap="sm">
          <Group gap="sm">
            <IconChartLine size={22} color="var(--c-primary-strong)" />
            <Title order={2} fz={22}>
              Как меняются баллы при изменении веса
            </Title>
          </Group>
          <Curves data={data} cityName={cityName} />
        </Stack>
      </Card>
    </>
  );
}
