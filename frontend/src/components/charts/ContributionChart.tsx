import { Box, Group, Paper, Stack, Text } from '@mantine/core';
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import type { CriterionValue, RunCriterion } from '../../api/types';
import { formatNumber } from '../../utils/format';
import { OTHER_COLOR, SERIES } from './palette';

export interface ContributionItem {
  key: string | number;
  label: string;
  values: CriterionValue[];
}

interface Series {
  key: string;
  name: string;
  color: string;
  codes: string[];
}

/** Не больше 8 цветных рядов: критерии с наибольшим весом, остальное — «Прочие критерии». */
function buildSeries(criteria: RunCriterion[]): Series[] {
  const active = [...criteria].filter((c) => c.weight > 0).sort((a, b) => b.weight - a.weight);
  const limit = active.length > SERIES.length ? SERIES.length - 1 : SERIES.length;
  const main: Series[] = active.slice(0, limit).map((c, i) => ({ key: c.code, name: c.name, color: SERIES[i], codes: [c.code] }));
  const rest = active.slice(limit);
  if (rest.length) main.push({ key: '__other', name: 'Прочие критерии', color: OTHER_COLOR, codes: rest.map((c) => c.code) });
  return main;
}

type Row = Record<string, number | string>;

function TooltipBox({
  active,
  payload,
  label,
  series,
}: {
  active?: boolean;
  payload?: { dataKey?: string | number; value?: number }[];
  label?: string;
  series: Series[];
}) {
  if (!active || !payload?.length) return null;
  const total = payload.reduce((s, p) => s + (typeof p.value === 'number' ? p.value : 0), 0);
  return (
    <Paper withBorder shadow="md" p="xs" radius="md" miw={220}>
      <Text fw={700} fz="sm" mb={4}>
        {label} — {formatNumber(total, 1)} из 100
      </Text>
      <Stack gap={2}>
        {series.map((s) => {
          const p = payload.find((x) => x.dataKey === s.key);
          return (
            <Group key={s.key} justify="space-between" gap="md" wrap="nowrap">
              <Group gap={6} wrap="nowrap">
                <Box w={10} h={10} style={{ background: s.color, borderRadius: 2 }} />
                <Text fz="xs">{s.name}</Text>
              </Group>
              <Text fz="xs" fw={700}>
                {formatNumber(typeof p?.value === 'number' ? p.value : 0, 1)}
              </Text>
            </Group>
          );
        })}
      </Stack>
    </Paper>
  );
}

/** Горизонтальная составная диаграмма: из каких критериев складывается балл каждой альтернативы. */
export function ContributionChart({ items, criteria }: { items: ContributionItem[]; criteria: RunCriterion[] }) {
  const series = buildSeries(criteria);
  const rows: Row[] = items.map((item) => {
    const row: Row = { label: item.label };
    for (const s of series) {
      row[s.key] = s.codes.reduce((sum, code) => {
        const v = item.values.find((x) => x.criterion_code === code);
        return sum + (v ? v.contribution * 100 : 0);
      }, 0);
    }
    return row;
  });
  const height = Math.max(160, rows.length * 44 + 48);

  return (
    <Stack gap="sm">
      <Box h={height}>
        <ResponsiveContainer width="100%" height="100%">
          <BarChart data={rows} layout="vertical" margin={{ top: 4, right: 16, left: 8, bottom: 4 }} barCategoryGap={10}>
            <CartesianGrid horizontal={false} stroke="#EAD9AE" />
            <XAxis type="number" domain={[0, 100]} tick={{ fill: '#6B5646', fontSize: 12 }} axisLine={false} tickLine={false} />
            <YAxis
              type="category"
              dataKey="label"
              width={120}
              tick={{ fill: '#2E1F14', fontSize: 13, fontWeight: 600 }}
              axisLine={false}
              tickLine={false}
            />
            <Tooltip content={<TooltipBox series={series} />} cursor={{ fill: 'rgba(254, 93, 38, .06)' }} />
            {series.map((s, i) => (
              <Bar
                key={s.key}
                dataKey={s.key}
                name={s.name}
                stackId="score"
                fill={s.color}
                stroke="#FFFBF2"
                strokeWidth={2}
                radius={i === series.length - 1 ? [0, 4, 4, 0] : 0}
                isAnimationActive={false}
              />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </Box>
      <Group gap="md" role="list" aria-label="Легенда">
        {series.map((s) => (
          <Group key={s.key} gap={6} wrap="nowrap" role="listitem">
            <Box w={12} h={12} style={{ background: s.color, borderRadius: 3 }} />
            <Text fz="sm" c="dimmed">
              {s.name}
            </Text>
          </Group>
        ))}
      </Group>
      <Text fz="xs" c="dimmed">
        Длина полосы — понятная оценка (сумма вкладов критериев, до 100). Чем длиннее цветной отрезок, тем сильнее этот
        критерий подтянул вариант вверх по сравнению с остальными кандидатами.
      </Text>
    </Stack>
  );
}
