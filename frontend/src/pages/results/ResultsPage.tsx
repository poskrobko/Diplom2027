import { useState, type ReactNode } from 'react';
import { Alert, Badge, Button, Card, Group, List, Progress, SimpleGrid, Stack, Text, ThemeIcon, Title } from '@mantine/core';
import {
  IconAdjustmentsHorizontal,
  IconAlertTriangle,
  IconArrowRight,
  IconBan,
  IconBulb,
  IconChartBar,
  IconCircleCheck,
  IconCircleMinus,
  IconInfoCircle,
  IconTable,
  IconTrophy,
} from '@tabler/icons-react';
import { Link, useParams } from 'react-router';
import { useRun } from '../../api/queries/recommendations';
import type { RecommendationResult, RecommendationRun, RunCriterion, RunDiplomaExtras } from '../../api/types';
import { PageHeader } from '../../components/PageHeader';
import { ScoreValue } from '../../components/badges';
import { ContributionChart } from '../../components/charts/ContributionChart';
import { EmptyState, ErrorState, LoadingState } from '../../components/states';
import { ValuesTable } from '../../components/ValuesTable';
import { formatDateTime, scoreToPercent } from '../../utils/format';
import { profileSummary } from '../../utils/summary';
import { ExplanationSlot, MethodTabsSlot, SensitivityButton } from '../../features/slots';
import { useMethodTabsActive } from '../../features/methods/useMethodTabsActive';
import { methodName } from '../../features/methods/agreement';
import { TopsisHelp } from './TopsisHelp';

const INITIAL_CARDS = 6;

function ResultCard({ r, runId, best }: { r: RecommendationResult; runId: number; best: boolean }) {
  return (
    <Card className={best ? 'best-card' : undefined} h="100%">
      <Stack gap="sm" h="100%">
        <Group justify="space-between" align="flex-start" wrap="nowrap">
          <Group gap="sm" wrap="nowrap" style={{ minWidth: 0 }}>
            <span className="rank-circle" data-best={best || undefined} aria-label={`${r.rank} место`}>
              {r.rank}
            </span>
            <Stack gap={0} style={{ minWidth: 0 }}>
              <Title order={3} lineClamp={1}>
                {r.city.name}
              </Title>
              <Text c="dimmed" fz="sm">
                {r.city.country.name}
              </Text>
            </Stack>
          </Group>
          {best && (
            <Badge className="badge-best" leftSection={<IconTrophy size={14} />} tt="none" size="lg">
              Лучший выбор
            </Badge>
          )}
        </Group>
        <Stack gap={4}>
          <Group justify="space-between" align="flex-end">
            <ScoreValue score={r.score} />
            <Text fz="xs" c="dimmed" ta="right">
              Соответствие вашим
              <br />
              предпочтениям
            </Text>
          </Group>
          <Progress value={scoreToPercent(r.score)} color={best ? 'amber' : 'tour'} radius="xl" size="md" aria-hidden />
        </Stack>
        <SimpleGrid cols={2} spacing="sm" style={{ flex: 1 }}>
          <Stack gap={4}>
            <Text fz="xs" fw={700} c="var(--c-success)" tt="uppercase">
              Сильные стороны
            </Text>
            {r.strengths.length ? (
              r.strengths.map((s) => (
                <Group key={s} gap={4} wrap="nowrap" align="flex-start">
                  <IconCircleCheck size={16} color="var(--c-success)" style={{ flexShrink: 0, marginTop: 2 }} />
                  <Text fz="sm">{s}</Text>
                </Group>
              ))
            ) : (
              <Text fz="sm" c="dimmed">
                —
              </Text>
            )}
          </Stack>
          <Stack gap={4}>
            <Text fz="xs" fw={700} c="var(--c-danger)" tt="uppercase">
              Слабые стороны
            </Text>
            {r.weaknesses.length ? (
              r.weaknesses.map((s) => (
                <Group key={s} gap={4} wrap="nowrap" align="flex-start">
                  <IconCircleMinus size={16} color="var(--c-danger)" style={{ flexShrink: 0, marginTop: 2 }} />
                  <Text fz="sm">{s}</Text>
                </Group>
              ))
            ) : (
              <Text fz="sm" c="dimmed">
                —
              </Text>
            )}
          </Stack>
        </SimpleGrid>
        <Group gap="xs" mt="xs">
          <Button
            component={Link}
            to={`/results/${runId}/cities/${r.city.id}`}
            rightSection={<IconArrowRight size={18} />}
            variant={best ? 'filled' : 'light'}
            style={{ flex: 1 }}
          >
            Подобрать отель и места
          </Button>
          <Button component={Link} to={`/catalog/cities/${r.city.id}`} variant="subtle">
            О городе
          </Button>
        </Group>
      </Stack>
    </Card>
  );
}

/** Рейтинг, справка о методе, разложение балла и таблица значений (TOPSIS; в дипломной редакции — и SAW/VIKOR). */
export function RankingSection({
  results,
  criteria,
  runId,
  help,
}: {
  results: RecommendationResult[];
  criteria: RunCriterion[];
  runId: number;
  help: ReactNode;
}) {
  const [showAll, setShowAll] = useState(false);
  const visible = showAll ? results : results.slice(0, INITIAL_CARDS);
  const chartItems = results.slice(0, 10).map((r) => ({ key: r.city.id, label: r.city.name, values: r.values }));
  return (
    <>
      <Stack gap="md">
        <Group justify="space-between" align="flex-end">
          <Title order={2}>Рейтинг направлений</Title>
          <Text c="dimmed" fz="sm">
            Подошло городов: {results.length}
          </Text>
        </Group>
        <SimpleGrid cols={{ base: 1, sm: 2, lg: 3 }} spacing="lg">
          {visible.map((r) => (
            <ResultCard key={r.city.id} r={r} runId={runId} best={r.rank === 1} />
          ))}
        </SimpleGrid>
        {results.length > INITIAL_CARDS && (
          <Group justify="center">
            <Button variant="subtle" onClick={() => setShowAll((v) => !v)}>
              {showAll ? 'Показать только лучшие' : `Показать все (${results.length})`}
            </Button>
          </Group>
        )}
      </Stack>

      {help}

      <Card>
        <Stack gap="sm">
          <Group gap="sm">
            <IconChartBar size={22} color="var(--c-primary-strong)" />
            <Title order={2} fz={22}>
              Из чего складывается балл
            </Title>
          </Group>
          <Text c="dimmed" fz="sm">
            {results.length > 10 ? 'Десять лучших городов. ' : ''}Наведите на полосу, чтобы увидеть вклад каждого критерия.
          </Text>
          <ContributionChart items={chartItems} criteria={criteria} />
        </Stack>
      </Card>

      <Card>
        <Stack gap="sm">
          <Group gap="sm">
            <IconTable size={22} color="var(--c-primary-strong)" />
            <Title order={2} fz={22}>
              Значения критериев
            </Title>
          </Group>
          <ValuesTable
            rows={results.map((r) => ({ key: r.city.id, rank: r.rank, label: r.city.name, values: r.values }))}
            criteria={criteria}
          />
        </Stack>
      </Card>
    </>
  );
}

export function ResultsPage() {
  const runId = Number(useParams().runId);
  const run = useRun(runId);
  // Дипломная редакция: при вкладках методов строка перечисляет все методы запуска.
  const methodCodes = useMethodTabsActive((run.data ?? { methods: [] }) as RecommendationRun & RunDiplomaExtras);

  if (run.isPending) return <LoadingState />;
  if (run.isError) return <ErrorState error={run.error} onRetry={() => void run.refetch()} />;
  const data = run.data;
  const results = [...data.results].sort((a, b) => a.rank - b.rank);
  const excluded = data.excluded.filter((e) => e.reason_code !== 'archived');

  return (
    <>
      <PageHeader
        crumbs={[{ label: 'История подборов', to: '/results' }, { label: `Подбор № ${data.run_id}` }]}
        title="Результаты подбора"
        subtitle={profileSummary(data.profile)}
        actions={
          <>
            <SensitivityButton runId={data.run_id} disabled={results.length < 2} />
            <Button component={Link} to="/preferences" variant="outline" leftSection={<IconAdjustmentsHorizontal size={18} />}>
              Изменить предпочтения
            </Button>
          </>
        }
      />
      <Stack gap="xl">
        <Group gap="sm" wrap="nowrap" align="flex-start">
          <ThemeIcon variant="light" color="tour" radius="xl" style={{ flexShrink: 0 }}>
            <IconChartBar size={16} />
          </ThemeIcon>
          <Text fw={600}>
            {methodCodes
              ? `Методы ранжирования: ${methodCodes.map((c) => methodName(c)).join(', ')} — сравните их на вкладках ниже`
              : `Метод ранжирования: ${data.method_name || 'TOPSIS'} (близость к идеальному варианту)`}{' '}
            <Text span c="dimmed" fz="sm" fw={400} style={{ whiteSpace: 'nowrap' }}>
              · {formatDateTime(data.created_at)}
            </Text>
          </Text>
        </Group>

        {data.warnings.map((w) => (
          <Alert key={w} color="amber" variant="light" icon={<IconAlertTriangle size={20} />}>
            {w}
          </Alert>
        ))}

        {results.length === 0 ? (
          <EmptyState
            icon={<IconBan size={34} />}
            title="Ни один город не прошёл ограничения"
            description="Попробуйте увеличить бюджет, допустимое время перелёта или выбрать другой месяц. Причины исключения — ниже."
            action={
              <Button component={Link} to="/preferences" leftSection={<IconAdjustmentsHorizontal size={18} />}>
                Изменить предпочтения
              </Button>
            }
          />
        ) : (
          <>
            <ExplanationSlot
              runId={data.run_id}
              template={data.explanation}
              fallback={
                data.explanation && (
                  <Card style={{ background: 'linear-gradient(135deg, #FFF8E1 0%, #FFFBF2 70%)' }}>
                    <Group gap="sm" mb="xs" wrap="nowrap">
                      <ThemeIcon color="amber" variant="filled" radius="xl" size={36}>
                        <IconBulb size={20} />
                      </ThemeIcon>
                      <Title order={2} fz={22}>
                        Почему мы это советуем
                      </Title>
                    </Group>
                    <Text style={{ whiteSpace: 'pre-line' }}>{data.explanation}</Text>
                  </Card>
                )
              }
            />

            <MethodTabsSlot
              run={data as RecommendationRun & RunDiplomaExtras}
              topsis={<RankingSection results={results} criteria={data.criteria} runId={data.run_id} help={<TopsisHelp />} />}
              renderRanking={(res, crit, help) => <RankingSection results={res} criteria={crit} runId={data.run_id} help={help} />}
            />
          </>
        )}

        {excluded.length > 0 && (
          <Card>
            <Group gap="sm" mb="sm">
              <IconBan size={22} color="var(--c-danger)" />
              <Title order={2} fz={22}>
                Не подошли по ограничениям
              </Title>
              <Badge variant="light" color="red" tt="none">
                {excluded.length}
              </Badge>
            </Group>
            <List spacing="xs" icon={<IconInfoCircle size={16} color="var(--c-ink-muted)" />} center>
              {excluded.map((e) => (
                <List.Item key={e.city.id}>
                  <Text fz="sm">
                    <b>
                      {e.city.name}
                    </b>{' '}
                    <Text span c="dimmed" fz="sm">
                      ({e.city.country.name})
                    </Text>{' '}
                    — {e.reason_text}
                  </Text>
                </List.Item>
              ))}
            </List>
          </Card>
        )}
      </Stack>
    </>
  );
}
