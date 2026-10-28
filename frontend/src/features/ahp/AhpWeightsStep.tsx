import { useEffect, useRef, useState, type ReactNode } from 'react';
import {
  Alert,
  Badge,
  Box,
  Button,
  Card,
  Group,
  Loader,
  Progress,
  SegmentedControl,
  Stack,
  Switch,
  Tabs,
  Text,
  ThemeIcon,
  Title,
} from '@mantine/core';
import { notifications } from '@mantine/notifications';
import {
  IconAlertTriangle,
  IconArrowLeft,
  IconArrowRight,
  IconChartBar,
  IconCircleCheck,
  IconInfoCircle,
  IconScale,
  IconWand,
} from '@tabler/icons-react';
import { Bar, BarChart, CartesianGrid, Cell, LabelList, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import { ApiError, errorText } from '../../api/client';
import type { AhpMatrixInput, AhpMatrixResult, AhpResult, WeightMode } from '../../api/types';
import { SERIES } from '../../components/charts/palette';
import { ErrorState, LoadingState } from '../../components/states';
import { CITY_CRITERIA, criterionName } from '../../data/criteria';
import { formatPercent } from '../../utils/format';
import { AhpHelp } from './AhpHelp';
import { useAhp, useSaveAhp, useSetWeightMode, type AhpState, type PairsByMatrix } from './api';
import { SaatyScale } from './SaatyScale';
import {
  AHP_GROUPS,
  CR_STYLE,
  crLevel,
  formatCr,
  formatSaaty,
  GROUPS_MATRIX_CODE,
  groupOf,
  HOTEL_MATRIX_CODE,
  itemName,
  MATRIX_DEFS,
  orientValue,
  pairKey,
  pairsOf,
  saatyPhrase,
  upperFromPairs,
  type MatrixDef,
} from './saaty';

// ---------- Индикатор согласованности ----------
function CrIndicator({ result, size }: { result: AhpMatrixResult | undefined; size: number }) {
  if (size <= 2) {
    return (
      <Alert color="green" variant="light" icon={<IconCircleCheck size={20} />} title="Согласованность: проверка не нужна">
        Для двух элементов ответы не могут противоречить друг другу, поэтому CR = 0.
      </Alert>
    );
  }
  if (!result) {
    return (
      <Alert color="ink" variant="light" icon={<Loader size={16} />} title="Проверяем согласованность…">
        Индекс согласованности (CR) появится после расчёта.
      </Alert>
    );
  }
  const level = crLevel(result.cr);
  const style = CR_STYLE[level];
  return (
    <Alert
      color={style.color}
      variant="light"
      icon={level === 'ok' ? <IconCircleCheck size={20} /> : <IconAlertTriangle size={20} />}
      title={`${style.label}: CR = ${formatCr(result.cr)}`}
    >
      <Stack gap={6}>
        <Progress.Root size="md" radius="xl" aria-label={`Индекс согласованности ${formatCr(result.cr)}`}>
          <Progress.Section value={Math.min(100, (result.cr / 0.3) * 100)} color={style.color} />
        </Progress.Root>
        <Text fz="sm">
          {style.hint} Норма — не больше 10 %. CR показывает, насколько ответы противоречат друг другу: 0 % — полностью
          согласованы.
        </Text>
      </Stack>
    </Alert>
  );
}

// ---------- Строка сравнения пары ----------
function PairRow({
  left,
  right,
  value,
  onChange,
  suggestion,
  onFix,
}: {
  left: string;
  right: string;
  value: number;
  onChange: (v: number) => void;
  suggestion: number | null;
  onFix: () => void;
}) {
  const flagged = suggestion !== null;
  return (
    <Card
      withBorder
      shadow="none"
      padding="md"
      style={flagged ? { borderColor: 'var(--c-danger)', boxShadow: '0 0 0 1px var(--c-danger)', background: '#FFF6F4' } : undefined}
    >
      <Stack gap="xs">
        <Group justify="space-between" wrap="nowrap" gap="sm">
          <Text fw={700} fz="sm" c="var(--c-primary-strong)" style={{ flex: 1 }}>
            {left}
          </Text>
          <Text fz="xs" c="dimmed">
            или
          </Text>
          <Text fw={700} fz="sm" c="#7A4E00" ta="right" style={{ flex: 1 }}>
            {right}
          </Text>
        </Group>
        <SaatyScale value={value} onChange={onChange} left={left} right={right} />
        <Text fz="sm" fw={600} ta="center">
          {saatyPhrase(value, left, right)}{' '}
          <Text span fz="xs" c="dimmed">
            (оценка {formatSaaty(value)})
          </Text>
        </Text>
        {flagged && (
          <Alert color="red" variant="light" icon={<IconAlertTriangle size={18} />} p="sm">
            <Stack gap={6}>
              <Text fz="sm">
                Эта оценка сильнее всего противоречит остальным ответам. Рекомендуемое значение:{' '}
                <b>{saatyPhrase(suggestion, left, right)}</b>.
              </Text>
              <Group>
                <Button size="xs" color="red" variant="filled" leftSection={<IconWand size={16} />} onClick={onFix}>
                  Исправить на рекомендуемое
                </Button>
              </Group>
            </Stack>
          </Alert>
        )}
      </Stack>
    </Card>
  );
}

// ---------- Итоговые веса ----------
const groupColor = (code: string) => {
  const g = groupOf(code);
  const i = g ? AHP_GROUPS.indexOf(g) : AHP_GROUPS.length;
  return SERIES[i % SERIES.length];
};

export function GlobalWeightsChart({ weights }: { weights: Record<string, number> }) {
  const data = CITY_CRITERIA.map((c) => ({ code: c.code, name: c.name, value: Math.round((weights[c.code] ?? 0) * 1000) / 10 }))
    .filter((d) => d.value > 0)
    .sort((a, b) => b.value - a.value);
  return (
    <Stack gap="sm">
      <Box h={Math.max(200, data.length * 34 + 40)}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={data} layout="vertical" margin={{ top: 4, right: 48, left: 8, bottom: 4 }}>
            <CartesianGrid horizontal={false} stroke="#EAD9AE" />
            <XAxis type="number" unit=" %" tick={{ fill: '#6B5646', fontSize: 12 }} axisLine={false} tickLine={false} />
            <YAxis type="category" dataKey="name" width={190} tick={{ fill: '#2E1F14', fontSize: 13, fontWeight: 600 }} axisLine={false} tickLine={false} />
            <Tooltip formatter={(v) => [`${String(v).replace('.', ',')} %`, 'Вес']} cursor={{ fill: 'rgba(254, 93, 38, .06)' }} />
            <Bar dataKey="value" radius={[0, 4, 4, 0]} isAnimationActive={false}>
              {data.map((d) => (
                <Cell key={d.code} fill={groupColor(d.code)} />
              ))}
              <LabelList dataKey="value" position="right" formatter={(v) => `${String(v).replace('.', ',')} %`} style={{ fill: '#2E1F14', fontSize: 12, fontWeight: 700 }} />
            </Bar>
          </BarChart>
        </ResponsiveContainer>
      </Box>
      <Group gap="md" role="list" aria-label="Группы критериев">
        {AHP_GROUPS.map((g, i) => (
          <Group key={g.code} gap={6} role="listitem" wrap="nowrap">
            <Box w={12} h={12} style={{ background: SERIES[i], borderRadius: 3 }} />
            <Text fz="sm" c="dimmed">
              {g.name}
            </Text>
          </Group>
        ))}
      </Group>
    </Stack>
  );
}

// ---------- Матрицы ----------
const QUESTIONS: Record<string, string> = {
  [GROUPS_MATRIX_CODE]: 'Что для вас важнее при выборе направления?',
  [HOTEL_MATRIX_CODE]: 'Что для вас важнее при выборе отеля?',
};

function buildMatrices(pairs: PairsByMatrix, useHotel: boolean): AhpMatrixInput[] {
  return MATRIX_DEFS.filter((m) => !m.optional || useHotel).map((m) => ({
    code: m.code,
    items: m.items,
    upper: upperFromPairs(m.items, pairs[m.code] ?? {}),
  }));
}

function LocalWeights({ def, result, names }: { def: MatrixDef; result: AhpMatrixResult | undefined; names?: Record<string, string> }) {
  if (!result) return null;
  return (
    <Card withBorder shadow="none" padding="md">
      <Text fw={700} fz="sm" mb="xs">
        Веса по вашим ответам
      </Text>
      <Stack gap={6}>
        {[...def.items]
          .sort((a, b) => (result.weights[b] ?? 0) - (result.weights[a] ?? 0))
          .map((code) => (
            <Group key={code} gap="sm" wrap="nowrap">
              <Text fz="sm" w={200} style={{ flexShrink: 0 }} lineClamp={1}>
                {itemName(code, names)}
              </Text>
              <Progress value={(result.weights[code] ?? 0) * 100} color="tour" size="md" radius="xl" style={{ flex: 1 }} aria-hidden />
              <Text fz="sm" fw={700} w={48} ta="right">
                {formatPercent(result.weights[code] ?? 0)}
              </Text>
            </Group>
          ))}
      </Stack>
    </Card>
  );
}

function MatrixPanel({
  def,
  pairs,
  onPair,
  result,
  names,
}: {
  def: MatrixDef;
  pairs: Record<string, number>;
  onPair: (key: string, v: number) => void;
  result: AhpMatrixResult | undefined;
  names?: Record<string, string>;
}) {
  const s = result && !result.consistent ? result.suggestion : null;
  const group = AHP_GROUPS.find((g) => g.code === def.code);
  return (
    <Stack gap="md">
      <Stack gap={4}>
        <Title order={3}>{QUESTIONS[def.code] ?? `Группа «${def.title}»: что для вас важнее?`}</Title>
        <Text fz="sm" c="dimmed">
          Для каждой пары нажмите на сегмент шкалы: ближе к краю — сильнее перевес. Центр — «одинаково важны».
          {group ? ` Сравнений в группе: ${pairsOf(def.items).length}.` : ''}
        </Text>
      </Stack>
      {def.code === GROUPS_MATRIX_CODE && (
        <Group gap="xs">
          {AHP_GROUPS.map((g, i) => (
            <Badge key={g.code} variant="light" color="ink" tt="none" size="lg" leftSection={<Box w={8} h={8} style={{ background: SERIES[i], borderRadius: 2 }} />}>
              {g.name}: {g.items.map((c) => criterionName(c).toLowerCase()).join(', ')}
            </Badge>
          ))}
        </Group>
      )}
      {pairsOf(def.items).map(([a, b]) => {
        const key = pairKey(a, b);
        const value = pairs[key] ?? 1;
        const suggested = s ? orientValue(s.recommended, s.row, s.col, a, b) : null;
        return (
          <PairRow
            key={key}
            left={itemName(a, names)}
            right={itemName(b, names)}
            value={value}
            onChange={(v) => onPair(key, v)}
            suggestion={suggested}
            onFix={() => suggested !== null && onPair(key, suggested)}
          />
        );
      })}
      <CrIndicator result={result} size={def.items.length} />
      <LocalWeights def={def} result={result} names={names} />
    </Stack>
  );
}

function AhpMatrices({ profileId, initial, onSaved }: { profileId: number; initial: AhpState; onSaved: () => void }) {
  const [pairs, setPairs] = useState<PairsByMatrix>(initial.pairs);
  const [useHotel, setUseHotel] = useState(initial.hotelUsed);
  const [result, setResult] = useState<AhpResult | null>(initial.result);
  // Пересчёт нужен сразу, если результата ещё нет (новый профиль: все пары «одинаково важны»).
  const [version, setVersion] = useState(initial.result ? 0 : 1);
  const [active, setActive] = useState<string>(GROUPS_MATRIX_CODE);
  const save = useSaveAhp(profileId);
  const requestNo = useRef(0);

  useEffect(() => {
    if (version === 0) return;
    const timer = window.setTimeout(() => {
      const no = ++requestNo.current;
      save
        .mutateAsync(buildMatrices(pairs, useHotel))
        .then((r) => {
          if (no === requestNo.current && r) setResult(r);
          onSaved();
        })
        .catch(() => undefined);
    }, 500);
    return () => window.clearTimeout(timer);
    // Пересчёт — только по изменению ответов (version), а не при каждом рендере.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [version]);

  const setPair = (matrix: string, key: string, v: number) => {
    setPairs((p) => ({ ...p, [matrix]: { ...(p[matrix] ?? {}), [key]: v } }));
    setVersion((n) => n + 1);
  };

  const defs = MATRIX_DEFS;
  const tabs = [...defs.map((d) => d.code), 'summary'];
  const index = tabs.indexOf(active);
  const resultOf = (code: string) => result?.matrices.find((m) => m.code === code);
  const statusIcon = (def: MatrixDef) => {
    if (def.optional && !useHotel) return null;
    const r = resultOf(def.code);
    if (!r) return null;
    return r.consistent ? <IconCircleCheck size={16} color="var(--c-success)" /> : <IconAlertTriangle size={16} color="var(--c-danger)" />;
  };
  const inconsistent = (result?.matrices ?? []).filter((m) => !m.consistent && (m.code !== HOTEL_MATRIX_CODE || useHotel));

  return (
    <Stack gap="md">
      <Group gap="sm" justify="space-between">
        <Text fz="sm" c="dimmed">
          Шесть небольших шагов: группы критериев, затем критерии внутри групп и (по желанию) отель. Веса пересчитываются сразу.
        </Text>
        {save.isPending && (
          <Group gap={6}>
            <Loader size="xs" />
            <Text fz="xs" c="dimmed">
              Пересчитываем веса…
            </Text>
          </Group>
        )}
      </Group>
      {save.isError && (
        <Alert color="red" variant="light" icon={<IconAlertTriangle size={18} />}>
          Не удалось пересчитать веса: {errorText(save.error)}
        </Alert>
      )}
      <Tabs value={active} onChange={(v) => v && setActive(v)} variant="pills" radius="md" keepMounted={false}>
        <Tabs.List mb="md" style={{ flexWrap: 'wrap', gap: 6 }}>
          {defs.map((d, i) => (
            <Tabs.Tab key={d.code} value={d.code} rightSection={statusIcon(d)} color="tour">
              {i + 1}. {d.title}
              {d.optional ? ' (необязательно)' : ''}
            </Tabs.Tab>
          ))}
          <Tabs.Tab value="summary" leftSection={<IconChartBar size={16} />} color="tour">
            Итог
          </Tabs.Tab>
        </Tabs.List>
        {defs.map((d) => (
          <Tabs.Panel key={d.code} value={d.code}>
            {d.optional && (
              <Switch
                color="tour"
                mb="md"
                checked={useHotel}
                onChange={(e) => {
                  setUseHotel(e.currentTarget.checked);
                  setVersion((n) => n + 1);
                }}
                label="Задать важность характеристик отеля попарными сравнениями"
                description="Если выключено, отели ранжируются по оценкам 0–5 из шага «Отель»."
              />
            )}
            {(!d.optional || useHotel) && (
              <MatrixPanel def={d} pairs={pairs[d.code] ?? {}} onPair={(key, v) => setPair(d.code, key, v)} result={resultOf(d.code)} names={{ ...initial.names, ...result?.names }} />
            )}
          </Tabs.Panel>
        ))}
        <Tabs.Panel value="summary">
          <Stack gap="md">
            {result ? (
              <>
                {inconsistent.length === 0 ? (
                  <Alert color="green" variant="light" icon={<IconCircleCheck size={20} />} title="Все ответы согласованы">
                    Подбор будет выполнен с этими весами. Вес критерия = вес группы × вес внутри группы.
                  </Alert>
                ) : (
                  <Alert color="red" variant="light" icon={<IconAlertTriangle size={20} />} title="Есть противоречивые ответы">
                    Исправьте отмеченные пары в шагах:{' '}
                    {inconsistent.map((m) => defs.find((d) => d.code === m.code)?.title ?? m.code).join(', ')}. Пока сравнения
                    несогласованы, подбор по ним выполнить нельзя.
                  </Alert>
                )}
                <Card withBorder shadow="none">
                  <Group gap="sm" mb="sm">
                    <IconChartBar size={20} color="var(--c-primary-strong)" />
                    <Title order={3}>Итоговые веса критериев</Title>
                  </Group>
                  <GlobalWeightsChart weights={result.global_weights} />
                </Card>
              </>
            ) : (
              <LoadingState variant="table" count={4} />
            )}
          </Stack>
        </Tabs.Panel>
      </Tabs>
      <Group justify="space-between">
        <Button variant="subtle" leftSection={<IconArrowLeft size={16} />} disabled={index <= 0} onClick={() => setActive(tabs[index - 1])}>
          Предыдущее сравнение
        </Button>
        <Button variant="light" rightSection={<IconArrowRight size={16} />} disabled={index >= tabs.length - 1} onClick={() => setActive(tabs[index + 1])}>
          {index === tabs.length - 2 ? 'К итоговым весам' : 'Следующее сравнение'}
        </Button>
      </Group>
    </Stack>
  );
}

/** Шаг «Важность» с переключателем способа: оценки 0–5 или попарные сравнения МАИ (флаг ahp).
 *  Сервер разрешает режим «ahp» только после сохранения сравнений, поэтому режим профиля
 *  переключается на «ahp» после первого успешного пересчёта весов. */
export function AhpWeightsStep({
  profileId,
  initialMode,
  onModeChange,
  ensureProfile,
  direct,
}: {
  profileId: number | null;
  /** null — способ ещё неизвестен (берётся из ответа GET /profiles/{id}/ahp). */
  initialMode: WeightMode | null;
  onModeChange: (mode: WeightMode) => void;
  ensureProfile: () => Promise<number | null>;
  direct: ReactNode;
}) {
  const [ownId, setOwnId] = useState<number | null>(null);
  const id = profileId ?? ownId;
  const ahp = useAhp(id);
  const [userMode, setUserMode] = useState<WeightMode | null>(null);
  const [switching, setSwitching] = useState(false);
  const setWeightMode = useSetWeightMode();
  // Режим, подтверждённый сервером: из ответа GET /ahp или после успешного PUT weight-mode.
  const [pushedMode, setPushedMode] = useState<WeightMode | null>(null);
  const serverMode = pushedMode ?? ahp.data?.weightMode ?? null;
  const mode: WeightMode = userMode ?? initialMode ?? ahp.data?.weightMode ?? 'direct';
  const modeUnknown = userMode === null && initialMode === null && id !== null && ahp.isPending;

  const pushMode = async (target: number, next: WeightMode) => {
    if (serverMode === next) return;
    try {
      await setWeightMode.mutateAsync({ id: target, mode: next });
      setPushedMode(next);
    } catch (e) {
      // «ahp_missing» — сравнения ещё не сохранены: режим будет включён после первого пересчёта.
      if (!(e instanceof ApiError && e.status === 400 && next === 'ahp')) throw e;
    }
  };

  const change = async (next: WeightMode) => {
    if (next === mode) return;
    setSwitching(true);
    try {
      let target = id;
      if (target === null && next === 'ahp') {
        target = await ensureProfile();
        if (target === null) return;
        setOwnId(target);
      }
      if (target !== null) await pushMode(target, next);
      setUserMode(next);
      onModeChange(next);
    } catch (e) {
      notifications.show({ color: 'red', title: 'Не удалось сменить способ', message: errorText(e) });
    } finally {
      setSwitching(false);
    }
  };

  const onSaved = () => {
    if (id !== null && mode === 'ahp') void pushMode(id, 'ahp').catch(() => undefined);
  };

  return (
    <Stack gap="md">
      <Card withBorder shadow="none" padding="md">
        <Stack gap="xs">
          <Group gap="sm" wrap="nowrap">
            <ThemeIcon variant="light" color="tour" radius="xl">
              <IconScale size={18} />
            </ThemeIcon>
            <Text fw={700}>Как задать важность критериев?</Text>
          </Group>
          <SegmentedControl
            fullWidth
            color="tour"
            value={mode}
            disabled={switching || modeUnknown}
            onChange={(v) => void change(v as WeightMode)}
            data={[
              { value: 'direct', label: 'Оценки 0–5' },
              { value: 'ahp', label: 'Попарные сравнения (МАИ)' },
            ]}
          />
          <Group gap={6} wrap="nowrap" align="flex-start">
            <IconInfoCircle size={16} color="var(--c-ink-muted)" style={{ flexShrink: 0, marginTop: 3 }} />
            <Text fz="sm" c="dimmed">
              {mode === 'direct'
                ? 'Быстрый способ: каждому критерию — оценка от 0 до 5.'
                : 'Точный способ: вы сравниваете критерии попарно («что важнее и насколько»), а система вычисляет веса и проверяет ответы на противоречия.'}
              {id === null && mode === 'direct' ? ' Для попарных сравнений профиль будет сохранён.' : ''}
            </Text>
          </Group>
        </Stack>
      </Card>
      {modeUnknown ? (
        <LoadingState variant="table" count={4} />
      ) : mode === 'direct' ? (
        direct
      ) : id !== null ? (
        <>
          <AhpHelp />
          {ahp.isPending ? (
            <LoadingState variant="table" count={5} />
          ) : ahp.isError ? (
            <ErrorState error={ahp.error} onRetry={() => void ahp.refetch()} title="Не удалось загрузить попарные сравнения" />
          ) : (
            <AhpMatrices key={id} profileId={id} initial={ahp.data} onSaved={onSaved} />
          )}
        </>
      ) : null}
    </Stack>
  );
}
