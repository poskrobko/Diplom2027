import { Badge, Card, Group, Skeleton, Stack, Text, ThemeIcon, Title, Tooltip } from '@mantine/core';
import { IconBulb, IconFileText, IconRobot } from '@tabler/icons-react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../api/client';
import type { RunExplanation } from '../../api/types';
import { formatDateTime } from '../../utils/format';

/** Обоснование запрашивается после показа результатов — модель отвечает до 60 с. */
function useExplanation(runId: number) {
  return useQuery({
    queryKey: ['run', runId, 'explanation'],
    queryFn: () => api.post<RunExplanation>(`/recommendations/${runId}/explanation`),
    staleTime: Infinity,
    retry: false,
  });
}

/** Блок «Почему мы это советуем» с текстом языковой модели (флаг ai_explanation).
 *  До ответа показывается шаблонное обоснование и индикатор загрузки. */
export function AiExplanation({ runId, template }: { runId: number; template: string }) {
  const q = useExplanation(runId);
  const loading = q.isPending;
  const data = q.data;
  const text = data?.text || template;
  const llm = data?.mode === 'llm';

  return (
    <Card style={{ background: 'linear-gradient(135deg, #FFF8E1 0%, #FFFBF2 70%)' }} aria-busy={loading}>
      <Group justify="space-between" gap="sm" mb="xs" wrap="wrap">
        <Group gap="sm" wrap="nowrap">
          <ThemeIcon color="amber" variant="filled" radius="xl" size={36}>
            <IconBulb size={20} />
          </ThemeIcon>
          <Title order={2} fz={22}>
            Почему мы это советуем
          </Title>
        </Group>
        {loading ? (
          <Badge variant="light" color="ink" tt="none" leftSection={<IconRobot size={14} />}>
            Языковая модель готовит подробное обоснование…
          </Badge>
        ) : data ? (
          <Tooltip
            label={
              llm
                ? `Текст написан языковой моделью по фактам подбора и проверен: в нём только города и числа из расчёта. ${formatDateTime(data.generated_at)}`
                : 'Языковая модель недоступна или не прошла проверку фактов — показан шаблонный текст.'
            }
            multiline
            maw={320}
            withArrow
          >
            <Badge
              variant={llm ? 'filled' : 'light'}
              color={llm ? 'amber' : 'ink'}
              tt="none"
              leftSection={llm ? <IconRobot size={14} /> : <IconFileText size={14} />}
            >
              {llm ? 'Сформировано языковой моделью' : 'Шаблон'}
            </Badge>
          </Tooltip>
        ) : (
          <Badge variant="light" color="ink" tt="none" leftSection={<IconFileText size={14} />}>
            Шаблон
          </Badge>
        )}
      </Group>
      {loading ? (
        <Stack gap={8}>
          {template && (
            <Text style={{ whiteSpace: 'pre-line' }} c="dimmed">
              {template}
            </Text>
          )}
          <Skeleton height={12} radius="xl" />
          <Skeleton height={12} radius="xl" width="92%" />
          <Skeleton height={12} radius="xl" width="75%" />
        </Stack>
      ) : (
        <Text style={{ whiteSpace: 'pre-line' }}>{text}</Text>
      )}
      {!loading && llm && (
        <Text fz="xs" c="dimmed" mt="sm">
          Решение принято методами многокритериального выбора; языковая модель только объясняет его словами.
        </Text>
      )}
    </Card>
  );
}
