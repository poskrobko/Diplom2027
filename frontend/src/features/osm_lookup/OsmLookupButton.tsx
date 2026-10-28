import { useState } from 'react';
import { Badge, Button, Card, Group, Modal, Stack, Text, TextInput } from '@mantine/core';
import { IconMapSearch, IconSearch, IconWorldPin } from '@tabler/icons-react';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../api/client';
import type { OsmCandidate } from '../../api/types';
import { ErrorState } from '../../components/states';
import { formatNumber } from '../../utils/format';

export interface OsmLookupProps {
  /** Начальный текст поиска — обычно название из формы. */
  query: string;
  cityId?: number | null;
  /** Что подставлять (для подписи): координаты, часы работы, название. */
  fills?: string;
  onPick: (c: OsmCandidate) => void;
}

function Results({ q, cityId, onPick }: { q: string; cityId?: number | null; onPick: (c: OsmCandidate) => void }) {
  const r = useQuery({
    queryKey: ['kb', 'osm', q, cityId ?? null],
    queryFn: () => api.get<OsmCandidate[]>('/kb/osm/search', { q, city_id: cityId ?? undefined }),
    staleTime: 24 * 3600_000,
    retry: false,
  });
  if (r.isPending) {
    return (
      <Text fz="sm" c="dimmed">
        Ищем в OpenStreetMap…
      </Text>
    );
  }
  if (r.isError) return <ErrorState error={r.error} title="Поиск не выполнен" onRetry={() => void r.refetch()} />;
  const list = Array.isArray(r.data) ? r.data : [];
  if (list.length === 0) {
    return (
      <Text fz="sm" c="dimmed">
        Ничего не найдено. Попробуйте уточнить название (например, добавить город).
      </Text>
    );
  }
  return (
    <Stack gap="xs">
      {list.map((c) => (
        <Card key={`${c.osm_type}-${c.osm_id}`} withBorder shadow="none" padding="sm">
          <Group justify="space-between" wrap="nowrap" align="flex-start" gap="sm">
            <Stack gap={2} style={{ minWidth: 0 }}>
              <Text fw={700}>{c.name || c.display_name.split(',')[0]}</Text>
              <Text fz="xs" c="dimmed" lineClamp={2}>
                {c.display_name}
              </Text>
              <Group gap={6} mt={2}>
                {c.category && (
                  <Badge size="sm" variant="light" color="ink" tt="none">
                    {c.category}
                  </Badge>
                )}
                <Badge size="sm" variant="light" color="tour" tt="none">
                  {formatNumber(c.lat, 5)}, {formatNumber(c.lon, 5)}
                </Badge>
                {c.opening_hours && (
                  <Badge size="sm" variant="light" color="amber" tt="none">
                    {c.opening_hours}
                  </Badge>
                )}
              </Group>
            </Stack>
            <Button size="xs" onClick={() => onPick(c)} style={{ flexShrink: 0 }}>
              Подставить
            </Button>
          </Group>
        </Card>
      ))}
    </Stack>
  );
}

/** Кнопка «Найти в OpenStreetMap» для форм базы знаний (флаг osm_lookup). */
export function OsmLookupButton({ query, cityId, fills = 'координаты', onPick }: OsmLookupProps) {
  const [opened, setOpened] = useState(false);
  const [text, setText] = useState('');
  const [submitted, setSubmitted] = useState<string | null>(null);

  const open = () => {
    setText(query);
    setSubmitted(query.trim().length >= 2 ? query.trim() : null);
    setOpened(true);
  };

  return (
    <>
      <Group gap="xs">
        <Button variant="light" size="xs" leftSection={<IconMapSearch size={16} />} onClick={open}>
          Найти в OpenStreetMap
        </Button>
        <Text fz="xs" c="dimmed">
          подставит {fills}
        </Text>
      </Group>
      <Modal opened={opened} onClose={() => setOpened(false)} size="lg" title={<Text fw={700}>Поиск в OpenStreetMap</Text>}>
        <Stack gap="md">
          <Text fz="sm" c="dimmed">
            Выберите подходящий объект — в форму будут подставлены {fills}. Данные © участники OpenStreetMap.
          </Text>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              // Окно открывается из формы объекта: событие не должно всплыть к ней через портал React.
              e.stopPropagation();
              if (text.trim().length >= 2) setSubmitted(text.trim());
            }}
          >
            <Group gap="xs" align="flex-end">
              <TextInput
                label="Название объекта"
                value={text}
                onChange={(e) => setText(e.currentTarget.value)}
                style={{ flex: 1 }}
                leftSection={<IconWorldPin size={16} />}
                data-autofocus
              />
              <Button type="submit" leftSection={<IconSearch size={16} />} disabled={text.trim().length < 2}>
                Найти
              </Button>
            </Group>
          </form>
          {submitted && (
            <Results
              q={submitted}
              cityId={cityId}
              onPick={(c) => {
                onPick(c);
                setOpened(false);
              }}
            />
          )}
        </Stack>
      </Modal>
    </>
  );
}
