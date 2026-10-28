import { useState, type ReactNode } from 'react';
import { Alert, Badge, Box, Card, Group, Stack, Table, Tabs, Text, ThemeIcon, Title, Tooltip } from '@mantine/core';
import { IconAlertTriangle, IconArrowsShuffle, IconCircleCheck, IconListNumbers, IconTrophy } from '@tabler/icons-react';
import type { RecommendationResult, RecommendationRun, RunCriterion, RunDiplomaExtras } from '../../api/types';
import { ErrorState, LoadingState } from '../../components/states';
import { plural } from '../../utils/format';
import { useAppConfig } from '../../config/ConfigContext';
import { SawHelp } from '../saw/SawHelp';
import { VikorConditions } from '../vikor/VikorConditions';
import { VikorHelp } from '../vikor/VikorHelp';
import { kendallVerdict, methodName, METHOD_SUBTITLES, rankSpread } from './agreement';
import { useMethodRun } from './api';

export type RenderRanking = (results: RecommendationResult[], criteria: RunCriterion[], help: ReactNode) => ReactNode;

type Run = RecommendationRun & RunDiplomaExtras;

const ORDER = ['topsis', 'saw', 'vikor'];

function useCityNames(run: Run) {
  const names = new Map(run.results.map((r) => [r.city.id, r.city.name]));
  return (id: number) => names.get(id) ?? `Город № ${id}`;
}

/** Бейдж согласия методов + коэффициент Кендалла простыми словами. */
function AgreementBanner({ run, codes }: { run: Run; codes: string[] }) {
  const nameOf = useCityNames(run);
  const leaders = codes.map((code) => {
    const m = run.methods?.find((x) => x.code === code);
    const top = m?.results.find((r) => r.rank === 1);
    return { code, leader: top?.city_id ?? null };
  });
  const same = run.agreement?.same_leader ?? new Set(leaders.map((l) => l.leader)).size === 1;
  const verdict = kendallVerdict(run.agreement?.kendall_w);
  return (
    <Card withBorder shadow="none" padding="md" style={{ background: same ? '#F1F8F3' : '#FFF8E8' }}>
      <Group gap="md" align="flex-start" wrap="wrap">
        <Group gap="sm" wrap="nowrap" style={{ flex: '1 1 320px' }} align="flex-start">
          <ThemeIcon color={same ? 'green' : 'amber'} variant="filled" radius="xl" size={36}>
            {same ? <IconCircleCheck size={20} /> : <IconArrowsShuffle size={20} />}
          </ThemeIcon>
          <Stack gap={2}>
            <Badge color={same ? 'green' : 'amber'} variant="filled" size="lg" tt="none">
              {same && leaders[0]?.leader !== null && leaders[0]?.leader !== undefined
                ? `Все методы согласны: лидер — ${nameOf(leaders[0].leader)}`
                : 'Методы расходятся'}
            </Badge>
            <Text fz="sm">
              {leaders
                .filter((l) => l.leader !== null)
                .map((l) => `${methodName(l.code)}: ${nameOf(l.leader as number)}`)
                .join(' · ')}
            </Text>
          </Stack>
        </Group>
        {run.agreement && (
          <Stack gap={2} style={{ flex: '1 1 320px' }}>
            <Text fw={700} fz="sm" c={verdict.color === 'red' ? 'var(--c-danger)' : verdict.color === 'green' ? 'var(--c-success)' : '#7A4E00'}>
              {verdict.title}
            </Text>
            <Text fz="sm" c="dimmed">
              Коэффициент Кендалла W показывает, насколько одинаково методы расставили города по местам: 1 — полностью
              одинаково, 0 — совсем по-разному. {verdict.text}
            </Text>
          </Stack>
        )}
      </Group>
    </Card>
  );
}

function ConsensusPanel({ run, codes }: { run: Run; codes: string[] }) {
  const nameOf = useCityNames(run);
  const rows = [...(run.consensus ?? [])].sort((a, b) => a.rank - b.rank);
  const m = rows.length;
  if (rows.length === 0) return <Alert color="ink" variant="light">Сводный рейтинг для этого подбора не рассчитан.</Alert>;
  return (
    <Stack gap="md">
      <Card>
        <Stack gap="sm">
          <Group gap="sm">
            <IconListNumbers size={22} color="var(--c-primary-strong)" />
            <Title order={2} fz={22}>
              Сводный рейтинг (метод Борда)
            </Title>
          </Group>
          <Text fz="sm" c="dimmed">
            Каждый метод — как отдельный член жюри. За место город получает очки: при {m} городах первое место даёт {m - 1}{' '}
            {plural(m - 1, ['очко', 'очка', 'очков'])}, последнее — 0. Очки по всем методам складываются; при равенстве выше тот, кто лучше по TOPSIS.
          </Text>
          <Box className="table-scroll">
            <Table striped highlightOnHover verticalSpacing="sm" miw={560} aria-label="Места городов по методам">
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Место</Table.Th>
                  <Table.Th>Город</Table.Th>
                  {codes.map((c) => (
                    <Table.Th key={c} ta="center">
                      {methodName(c)}
                    </Table.Th>
                  ))}
                  <Table.Th ta="right">Очки Борда</Table.Th>
                  <Table.Th ta="center">Согласие</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {rows.map((r) => {
                  const spread = rankSpread(r.ranks);
                  return (
                    <Table.Tr key={r.city_id} style={r.rank === 1 ? { background: 'rgba(245, 221, 97, .35)' } : undefined}>
                      <Table.Td>
                        <Group gap={6} wrap="nowrap">
                          <span className="rank-circle" data-best={r.rank === 1 || undefined} style={{ minWidth: 34, height: 34, fontSize: 14 }}>
                            {r.rank}
                          </span>
                          {r.rank === 1 && <IconTrophy size={18} color="#B57500" aria-label="Лучший по сводному рейтингу" />}
                        </Group>
                      </Table.Td>
                      <Table.Td fw={700}>{nameOf(r.city_id)}</Table.Td>
                      {codes.map((c) => (
                        <Table.Td key={c} ta="center">
                          <Badge variant={r.ranks[c] === 1 ? 'filled' : 'light'} color={r.ranks[c] === 1 ? 'sun' : 'ink'} tt="none" size="lg">
                            {r.ranks[c] ?? '—'}
                          </Badge>
                        </Table.Td>
                      ))}
                      <Table.Td ta="right" fw={800}>
                        {r.borda}
                      </Table.Td>
                      <Table.Td ta="center">
                        {spread === 0 ? (
                          <Tooltip label="Все методы поставили город на одно место" withArrow>
                            <Badge color="green" variant="light" tt="none" leftSection={<IconCircleCheck size={12} />}>
                              одинаково
                            </Badge>
                          </Tooltip>
                        ) : (
                          <Tooltip label={`Места по методам отличаются на ${spread}`} withArrow>
                            <Badge color={spread >= 3 ? 'red' : 'amber'} variant="light" tt="none" leftSection={<IconAlertTriangle size={12} />}>
                              разброс {spread}
                            </Badge>
                          </Tooltip>
                        )}
                      </Table.Td>
                    </Table.Tr>
                  );
                })}
              </Table.Tbody>
            </Table>
          </Box>
        </Stack>
      </Card>
    </Stack>
  );
}

function MethodPanel({ run, code, renderRanking }: { run: Run; code: string; renderRanking: RenderRanking }) {
  const q = useMethodRun(run.run_id, code, true);
  const nameOf = useCityNames(run);
  const summary = run.methods?.find((m) => m.code === code);
  if (q.isPending) return <LoadingState />;
  if (q.isError) return <ErrorState error={q.error} onRetry={() => void q.refetch()} title={`Не удалось загрузить рейтинг ${methodName(code)}`} />;
  const results = [...q.data.results].sort((a, b) => a.rank - b.rank);
  const vikor = q.data.vikor ?? summary?.vikor;
  const help = code === 'saw' ? <SawHelp /> : code === 'vikor' ? <VikorHelp /> : null;
  return (
    <Stack gap="xl">
      <Text fw={600}>
        Метод ранжирования: {methodName(code, summary?.name)} ({METHOD_SUBTITLES[code] ?? 'многокритериальный выбор'})
      </Text>
      {code === 'vikor' && vikor && <VikorConditions vikor={vikor} nameOf={nameOf} />}
      {renderRanking(results, q.data.criteria ?? run.criteria, help)}
    </Stack>
  );
}

/** Вкладки «TOPSIS / SAW / VIKOR / Сводный рейтинг» (флаги saw, vikor). */
export function MethodTabs({ run, topsis, renderRanking }: { run: Run; topsis: ReactNode; renderRanking: RenderRanking }) {
  const { isEnabled } = useAppConfig();
  const codes = ORDER.filter((c) => c === 'topsis' || ((run.methods ?? []).some((m) => m.code === c) && isEnabled(c as 'saw' | 'vikor')));
  const [tab, setTab] = useState<string>('topsis');
  const hasConsensus = (run.consensus?.length ?? 0) > 0;
  return (
    <Stack gap="lg">
      <AgreementBanner run={run} codes={codes} />
      <Tabs value={tab} onChange={(v) => v && setTab(v)} keepMounted={false}>
        <Tabs.List mb="lg" style={{ flexWrap: 'wrap' }}>
          {codes.map((c) => (
            <Tabs.Tab key={c} value={c}>
              {methodName(c)}
            </Tabs.Tab>
          ))}
          {hasConsensus && (
            <Tabs.Tab value="consensus" leftSection={<IconListNumbers size={18} />}>
              Сводный рейтинг
            </Tabs.Tab>
          )}
        </Tabs.List>
        <Tabs.Panel value="topsis">
          <Stack gap="xl">
            <Text fw={600}>Метод ранжирования: TOPSIS ({METHOD_SUBTITLES.topsis})</Text>
            {topsis}
          </Stack>
        </Tabs.Panel>
        {codes
          .filter((c) => c !== 'topsis')
          .map((c) => (
            <Tabs.Panel key={c} value={c}>
              <MethodPanel run={run} code={c} renderRanking={renderRanking} />
            </Tabs.Panel>
          ))}
        {hasConsensus && (
          <Tabs.Panel value="consensus">
            <ConsensusPanel run={run} codes={codes} />
          </Tabs.Panel>
        )}
      </Tabs>
    </Stack>
  );
}
