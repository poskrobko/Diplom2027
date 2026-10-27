import { Box, Group, Table, Text, Tooltip } from '@mantine/core';
import { IconArrowDown, IconArrowUp } from '@tabler/icons-react';
import type { CriterionValue, RunCriterion } from '../api/types';
import { formatPercent } from '../utils/format';

export interface ValuesRow {
  key: string | number;
  rank: number;
  label: string;
  values: CriterionValue[];
}

/** Таблица «альтернативы × критерии» с отображаемыми значениями (display_value). */
export function ValuesTable({ rows, criteria, firstColumn = 'Город' }: { rows: ValuesRow[]; criteria: RunCriterion[]; firstColumn?: string }) {
  const cols = criteria.filter((c) => c.weight > 0);
  return (
    <Box className="table-scroll">
      <Table striped highlightOnHover withTableBorder verticalSpacing="xs" fz="sm" miw={Math.max(560, 140 + cols.length * 110)}>
        <Table.Thead>
          <Table.Tr>
            <Table.Th w={48}>№</Table.Th>
            <Table.Th>{firstColumn}</Table.Th>
            {cols.map((c) => (
              <Table.Th key={c.code} ta="right" style={{ whiteSpace: 'normal', minWidth: 100 }}>
                <Tooltip label={c.direction === 'min' ? 'Чем меньше, тем лучше' : 'Чем больше, тем лучше'} withArrow>
                  <Group gap={2} justify="flex-end" wrap="nowrap">
                    {c.direction === 'min' ? <IconArrowDown size={14} aria-label="меньше — лучше" /> : <IconArrowUp size={14} aria-label="больше — лучше" />}
                    <span>{c.name}</span>
                  </Group>
                </Tooltip>
                <Text fz="xs" c="dimmed" fw={600}>
                  вес {formatPercent(c.weight)}
                </Text>
              </Table.Th>
            ))}
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {rows.map((r) => (
            <Table.Tr key={r.key}>
              <Table.Td fw={700}>{r.rank}</Table.Td>
              <Table.Td fw={700} style={{ whiteSpace: 'nowrap' }}>
                {r.label}
              </Table.Td>
              {cols.map((c) => {
                const v = r.values.find((x) => x.criterion_code === c.code);
                return (
                  <Table.Td key={c.code} ta="right" style={{ whiteSpace: 'nowrap' }}>
                    {v ? v.display_value : '—'}
                  </Table.Td>
                );
              })}
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
    </Box>
  );
}
