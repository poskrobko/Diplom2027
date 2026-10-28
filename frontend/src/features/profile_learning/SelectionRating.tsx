import { useState } from 'react';
import {
  ActionIcon,
  Alert,
  Badge,
  Box,
  Button,
  Card,
  Group,
  Rating,
  SimpleGrid,
  Stack,
  Table,
  Text,
  Textarea,
  Title,
  Tooltip,
} from '@mantine/core';
import { notifications } from '@mantine/notifications';
import { IconArrowRight, IconCheck, IconStars, IconThumbDown, IconThumbUp, IconUserCheck } from '@tabler/icons-react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { api } from '../../api/client';
import { useRun } from '../../api/queries/recommendations';
import type { RatingInput, RatingResponse, SelectionDiploma, WeightSuggestion } from '../../api/types';
import { ActionError } from '../../components/states';
import { CITY_CRITERIA, criterionName, WEIGHT_LABELS } from '../../data/criteria';

const RATING_LABELS = ['', 'Совсем не подошло', 'Скорее не подошло', 'Нормально', 'Хорошо', 'Отлично'];

type Sentiment = 'liked' | 'disliked' | null;

function initialRating(s: SelectionDiploma): { rating: number; liked: string[]; disliked: string[]; comment: string } {
  const r = s.rating;
  if (typeof r === 'number') return { rating: r, liked: [], disliked: [], comment: '' };
  if (r && typeof r === 'object') return { rating: r.rating ?? 0, liked: r.liked ?? [], disliked: r.disliked ?? [], comment: r.comment ?? '' };
  return { rating: 0, liked: [], disliked: [], comment: '' };
}

function SuggestionView({ suggestion, profileId, onApplied }: { suggestion: WeightSuggestion; profileId: number | null; onApplied: () => void }) {
  const qc = useQueryClient();
  const apply = useMutation({
    mutationFn: (id: number) => api.post<unknown>(`/profiles/${id}/apply-suggestion`, { weights: suggestion.weights_after }),
    onSuccess: (_r, id) => {
      void qc.invalidateQueries({ queryKey: ['profile', id] });
      void qc.invalidateQueries({ queryKey: ['profiles'] });
      void qc.invalidateQueries({ queryKey: ['profile-versions', id] });
    },
  });
  const changes = suggestion.changes.filter((c) => c.from !== c.to);
  const doApply = async () => {
    if (profileId === null) return;
    try {
      await apply.mutateAsync(profileId);
      notifications.show({
        color: 'green',
        title: 'Веса профиля обновлены',
        message: 'Создана новая версия профиля — прежнюю можно восстановить в разделе «Мои профили».',
        icon: <IconCheck size={18} />,
      });
      onApplied();
    } catch {
      /* ошибка ниже */
    }
  };
  if (changes.length === 0) {
    return (
      <Alert color="green" variant="light" icon={<IconCheck size={18} />} title="Менять веса не нужно">
        Ваша оценка согласуется с текущими предпочтениями профиля.
      </Alert>
    );
  }
  return (
    <Card withBorder shadow="none" style={{ background: '#FFF8E8' }}>
      <Stack gap="sm">
        <Title order={3}>Предлагаем уточнить профиль</Title>
        <Text fz="sm" c="dimmed">
          По вашей оценке система предлагает изменить важность критериев — так следующие подборы точнее совпадут с вашими
          ожиданиями. Изменения не применяются без вашего согласия.
        </Text>
        <Box className="table-scroll">
          <Table verticalSpacing="sm" miw={520} aria-label="Предлагаемые изменения весов">
            <Table.Thead>
              <Table.Tr>
                <Table.Th>Критерий</Table.Th>
                <Table.Th ta="center">Было → стало</Table.Th>
                <Table.Th>Почему</Table.Th>
              </Table.Tr>
            </Table.Thead>
            <Table.Tbody>
              {changes.map((c) => (
                <Table.Tr key={c.code}>
                  <Table.Td fw={700}>{c.name || criterionName(c.code)}</Table.Td>
                  <Table.Td ta="center">
                    <Group gap={6} justify="center" wrap="nowrap">
                      <Tooltip label={WEIGHT_LABELS[c.from]} withArrow>
                        <Badge variant="light" color="ink" size="lg">
                          {c.from}
                        </Badge>
                      </Tooltip>
                      <IconArrowRight size={16} />
                      <Tooltip label={WEIGHT_LABELS[c.to]} withArrow>
                        <Badge variant="filled" color={c.to > c.from ? 'green' : 'red'} size="lg">
                          {c.to}
                        </Badge>
                      </Tooltip>
                    </Group>
                  </Table.Td>
                  <Table.Td fz="sm">{c.reason}</Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        </Box>
        <ActionError error={apply.error} />
        {profileId === null ? (
          <Alert color="amber" variant="light">
            Профиль, по которому выполнен подбор, не найден — применить изменения нельзя.
          </Alert>
        ) : (
          <Group>
            <Button leftSection={<IconUserCheck size={18} />} onClick={() => void doApply()} loading={apply.isPending}>
              Применить к профилю
            </Button>
          </Group>
        )}
      </Stack>
    </Card>
  );
}

/** Блок «Оцените подборку» (флаг profile_learning). */
export function SelectionRating({ selection }: { selection: SelectionDiploma }) {
  const run = useRun(selection.run_id);
  const init = initialRating(selection);
  const [rating, setRating] = useState(init.rating);
  const [marks, setMarks] = useState<Record<string, Sentiment>>(() => ({
    ...Object.fromEntries(init.liked.map((c) => [c, 'liked' as const])),
    ...Object.fromEntries(init.disliked.map((c) => [c, 'disliked' as const])),
  }));
  const [comment, setComment] = useState(init.comment);
  const [suggestion, setSuggestion] = useState<WeightSuggestion | null>(null);
  const [applied, setApplied] = useState(false);
  const [warning, setWarning] = useState<string | null>(null);
  const [respProfileId, setRespProfileId] = useState<number | null>(null);
  const qc = useQueryClient();
  const send = useMutation({
    mutationFn: (body: RatingInput) => api.put<RatingResponse>(`/selections/${selection.id}/rating`, body),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['selection', selection.id] }),
  });
  const profileId = respProfileId ?? selection.profile_id ?? suggestion?.profile_id ?? run.data?.profile.id ?? null;

  const toggle = (code: string, s: Exclude<Sentiment, null>) => setMarks((m) => ({ ...m, [code]: m[code] === s ? null : s }));

  const submit = async () => {
    try {
      const r = await send.mutateAsync({
        rating,
        liked: Object.entries(marks).filter(([, v]) => v === 'liked').map(([k]) => k),
        disliked: Object.entries(marks).filter(([, v]) => v === 'disliked').map(([k]) => k),
        comment: comment.trim(),
      });
      setSuggestion(r?.suggestion ?? null);
      setWarning(r?.warning ?? null);
      setRespProfileId(r?.profile_id ?? null);
      setApplied(false);
      notifications.show({ color: 'green', title: 'Спасибо за оценку', message: 'Оценка сохранена.' });
    } catch {
      /* ошибка ниже */
    }
  };

  return (
    <Card>
      <Stack gap="md">
        <Group gap="sm">
          <IconStars size={24} color="var(--c-primary-strong)" />
          <Title order={2} fz={22}>
            Оцените подборку
          </Title>
        </Group>
        <Text c="dimmed" fz="sm">
          Ваша оценка помогает уточнить профиль: система предложит, какие критерии стоит сделать важнее или менее важными.
        </Text>
        <Group gap="md" align="center">
          <Rating value={rating} onChange={setRating} size="xl" color="amber" aria-label="Оценка подборки от 1 до 5" />
          <Text fw={700}>{rating ? `${rating} из 5 — ${RATING_LABELS[rating]}` : 'Поставьте оценку'}</Text>
        </Group>
        <Stack gap={6}>
          <Text fw={700} fz="sm">
            Что понравилось и что нет (необязательно)
          </Text>
          <SimpleGrid cols={{ base: 1, sm: 2, lg: 3 }} spacing="xs">
            {CITY_CRITERIA.map((c) => {
              const m = marks[c.code] ?? null;
              return (
                <Group
                  key={c.code}
                  justify="space-between"
                  wrap="nowrap"
                  px="sm"
                  py={6}
                  style={{
                    border: '1px solid var(--c-border)',
                    borderRadius: 10,
                    background: m === 'liked' ? '#EAF6EF' : m === 'disliked' ? '#FCEDEC' : '#FFFFFF',
                  }}
                >
                  <Text fz="sm" fw={600} lineClamp={1}>
                    {c.name}
                  </Text>
                  <Group gap={4} wrap="nowrap">
                    <Tooltip label="Понравилось" withArrow>
                      <ActionIcon
                        variant={m === 'liked' ? 'filled' : 'subtle'}
                        color="green"
                        aria-label={`${c.name}: понравилось`}
                        aria-pressed={m === 'liked'}
                        onClick={() => toggle(c.code, 'liked')}
                      >
                        <IconThumbUp size={18} />
                      </ActionIcon>
                    </Tooltip>
                    <Tooltip label="Не понравилось" withArrow>
                      <ActionIcon
                        variant={m === 'disliked' ? 'filled' : 'subtle'}
                        color="red"
                        aria-label={`${c.name}: не понравилось`}
                        aria-pressed={m === 'disliked'}
                        onClick={() => toggle(c.code, 'disliked')}
                      >
                        <IconThumbDown size={18} />
                      </ActionIcon>
                    </Tooltip>
                  </Group>
                </Group>
              );
            })}
          </SimpleGrid>
        </Stack>
        <Textarea label="Комментарий" placeholder="Например: море было холодным, зато отличная кухня" autosize minRows={2} maxLength={1000} value={comment} onChange={(e) => setComment(e.currentTarget.value)} />
        <ActionError error={send.error} />
        <Group>
          <Button onClick={() => void submit()} loading={send.isPending} disabled={rating === 0}>
            Сохранить оценку
          </Button>
        </Group>
        {warning && (
          <Alert color="amber" variant="light">
            {warning}
          </Alert>
        )}
        {suggestion && !applied && <SuggestionView suggestion={suggestion} profileId={profileId} onApplied={() => setApplied(true)} />}
        {applied && (
          <Alert color="green" variant="light" icon={<IconCheck size={18} />} title="Профиль обновлён">
            Создана новая версия профиля с уточнёнными оценками важности — следующий подбор по оценкам 0–5 учтёт их.
          </Alert>
        )}
      </Stack>
    </Card>
  );
}
