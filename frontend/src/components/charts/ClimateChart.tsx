import { Box, Group, Paper, SimpleGrid, Stack, Table, Text, Title } from '@mantine/core';
import { Bar, BarChart, CartesianGrid, ComposedChart, Line, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts';
import type { ClimateMonth } from '../../api/types';
import { formatNumber, formatTemp, monthName } from '../../utils/format';
import { CHART } from './palette';

interface Row {
  month: string;
  monthFull: string;
  temp: number;
  sea: number | null;
  precip: number;
}

function TooltipBox({ active, payload }: { active?: boolean; payload?: { payload: Row }[] }) {
  if (!active || !payload?.length) return null;
  const r = payload[0].payload;
  return (
    <Paper withBorder shadow="md" p="xs" radius="md">
      <Text fw={700} fz="sm" mb={2}>
        {r.monthFull}
      </Text>
      <Text fz="sm">Воздух: {formatTemp(r.temp)}</Text>
      {r.sea !== null && <Text fz="sm">Море: {formatTemp(r.sea)}</Text>}
      <Text fz="sm">Осадки: {formatNumber(r.precip, 0)} мм</Text>
    </Paper>
  );
}

function Legend({ items }: { items: { color: string; label: string; line?: boolean }[] }) {
  return (
    <Group gap="md">
      {items.map((i) => (
        <Group key={i.label} gap={6} wrap="nowrap">
          <Box w={i.line ? 18 : 12} h={i.line ? 3 : 12} style={{ background: i.color, borderRadius: i.line ? 2 : 3 }} />
          <Text fz="sm" c="dimmed">
            {i.label}
          </Text>
        </Group>
      ))}
    </Group>
  );
}

const axisTick = { fill: CHART.axis, fontSize: 12 };

/** Климат по месяцам: два отдельных графика с общей осью месяцев (температура и осадки — разные шкалы). */
export function ClimateChart({ climate, highlightMonth }: { climate: ClimateMonth[]; highlightMonth?: number }) {
  const rows: Row[] = [...climate]
    .sort((a, b) => a.month - b.month)
    .map((c) => ({
      month: monthName(c.month, 'short'),
      monthFull: monthName(c.month, 'nominative', true),
      temp: c.avg_temp_c,
      sea: c.sea_temp_c,
      precip: c.precipitation_mm,
    }));
  const hasSea = rows.some((r) => r.sea !== null);

  return (
    <Stack gap="lg">
      <SimpleGrid cols={{ base: 1, lg: 2 }} spacing="lg">
        <Stack gap="xs">
          <Group justify="space-between" align="flex-end">
            <Title order={4}>Средняя температура, °C</Title>
            <Legend
              items={[
                { color: CHART.temp, label: 'Воздух' },
                ...(hasSea ? [{ color: CHART.sea, label: 'Море', line: true }] : []),
              ]}
            />
          </Group>
          <Box h={260}>
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={rows} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
                <CartesianGrid vertical={false} stroke={CHART.grid} />
                <XAxis dataKey="month" tick={axisTick} axisLine={{ stroke: CHART.grid }} tickLine={false} />
                <YAxis tick={axisTick} axisLine={false} tickLine={false} />
                <Tooltip content={<TooltipBox />} cursor={{ fill: 'rgba(254, 93, 38, .08)' }} />
                <Bar dataKey="temp" name="Воздух" fill={CHART.temp} radius={[4, 4, 0, 0]} maxBarSize={28} isAnimationActive={false} />
                {hasSea && (
                  <Line
                    dataKey="sea"
                    name="Море"
                    stroke={CHART.sea}
                    strokeWidth={2}
                    dot={{ r: 4, fill: CHART.sea, stroke: '#FFFBF2', strokeWidth: 2 }}
                    connectNulls
                    isAnimationActive={false}
                  />
                )}
              </ComposedChart>
            </ResponsiveContainer>
          </Box>
        </Stack>
        <Stack gap="xs">
          <Title order={4}>Осадки, мм</Title>
          <Box h={260}>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={rows} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
                <CartesianGrid vertical={false} stroke={CHART.grid} />
                <XAxis dataKey="month" tick={axisTick} axisLine={{ stroke: CHART.grid }} tickLine={false} />
                <YAxis tick={axisTick} axisLine={false} tickLine={false} />
                <Tooltip content={<TooltipBox />} cursor={{ fill: 'rgba(42, 120, 214, .08)' }} />
                <Bar dataKey="precip" name="Осадки" fill={CHART.precip} radius={[4, 4, 0, 0]} maxBarSize={28} isAnimationActive={false} />
              </BarChart>
            </ResponsiveContainer>
          </Box>
        </Stack>
      </SimpleGrid>

      <Box className="table-scroll">
        <Table striped withTableBorder fz="sm" miw={640} aria-label="Климат по месяцам">
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Показатель</Table.Th>
              {rows.map((r, i) => (
                <Table.Th
                  key={r.month}
                  ta="center"
                  style={highlightMonth === i + 1 ? { background: 'rgba(245, 221, 97, .5)' } : undefined}
                >
                  {r.month}
                </Table.Th>
              ))}
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            <Table.Tr>
              <Table.Td>Воздух, °C</Table.Td>
              {rows.map((r) => (
                <Table.Td key={r.month} ta="center">
                  {formatNumber(r.temp, 1)}
                </Table.Td>
              ))}
            </Table.Tr>
            {hasSea && (
              <Table.Tr>
                <Table.Td>Море, °C</Table.Td>
                {rows.map((r) => (
                  <Table.Td key={r.month} ta="center">
                    {r.sea === null ? '—' : formatNumber(r.sea, 1)}
                  </Table.Td>
                ))}
              </Table.Tr>
            )}
            <Table.Tr>
              <Table.Td>Осадки, мм</Table.Td>
              {rows.map((r) => (
                <Table.Td key={r.month} ta="center">
                  {formatNumber(r.precip, 0)}
                </Table.Td>
              ))}
            </Table.Tr>
          </Table.Tbody>
        </Table>
      </Box>
    </Stack>
  );
}
