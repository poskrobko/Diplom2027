import { useState } from 'react';
import { Alert, Button, Card, Group, Radio, Stack, Text, TextInput, Title } from '@mantine/core';
import { IconAlertTriangle, IconBookmarkPlus, IconInfoCircle, IconRoute } from '@tabler/icons-react';
import { useMutation } from '@tanstack/react-query';
import { api } from '../../api/client';
import type { Attraction, RoutePlan, RouteRequest } from '../../api/types';
import { ActionError, EmptyState } from '../../components/states';
import { formatNights } from '../../utils/format';
import { normalizeRoute, scheduledIds } from './normalize';
import { RouteView } from './RouteView';

export interface RouteTabProps {
  runId: number;
  cityId: number;
  hotelId: number | null;
  hotelName: string | null;
  /** Точка начала дня, если сервер не вернул её в ответе (координаты отеля или центра города). */
  start: { lat: number; lon: number } | null;
  checkedIds: number[];
  attractions: Attraction[];
  nights?: number;
  /** Сохранить подборку с маршрутом; attraction_ids — места маршрута в порядке посещения. */
  onSave: (extra: { route: unknown; attraction_ids: number[] }) => Promise<void>;
  saving: boolean;
  saveError: unknown;
}

/** Вкладка «Маршрут» в подборе внутри города (флаг route). */
export function RouteTab({ runId, cityId, hotelId, hotelName, start, checkedIds, attractions, nights, onSave, saving, saveError }: RouteTabProps) {
  const [source, setSource] = useState<'checked' | 'auto'>(checkedIds.length ? 'checked' : 'auto');
  const [dateFrom, setDateFrom] = useState('');
  const [built, setBuilt] = useState<{ raw: unknown; plan: RoutePlan; key: string } | null>(null);
  const build = useMutation({
    mutationFn: (body: RouteRequest) => api.post<unknown>(`/recommendations/${runId}/cities/${cityId}/route`, body),
  });

  const requestKey = JSON.stringify([hotelId, source, source === 'checked' ? [...checkedIds].sort() : null, dateFrom]);
  const outdated = built !== null && built.key !== requestKey;

  const run = async () => {
    try {
      const raw = await build.mutateAsync({
        hotel_id: hotelId,
        attraction_ids: source === 'checked' ? checkedIds : null,
        date_from: dateFrom || null,
      });
      const plan = normalizeRoute(raw, attractions);
      if (plan && !plan.start) plan.start = start;
      if (plan) setBuilt({ raw, plan, key: requestKey });
    } catch {
      /* ошибка показывается ниже */
    }
  };

  return (
    <Stack gap="lg">
      <Card>
        <Stack gap="md">
          <Group gap="sm">
            <IconRoute size={22} color="var(--c-primary-strong)" />
            <Title order={2} fz={22}>
              Маршрут по дням
            </Title>
          </Group>
          <Text c="dimmed" fz="sm">
            Система распределит места по дням поездки{nights ? ` (${formatNights(nights)}, не более 14 дней)` : ''}: учтёт часы работы,
            время на посещение и переходы от отеля, а затем упорядочит места внутри дня так, чтобы путь был короче.
          </Text>
          <Radio.Group value={source} onChange={(v) => setSource(v as 'checked' | 'auto')} label="Какие места включить">
            <Stack gap={6} mt={6}>
              <Radio value="checked" color="tour" label={`Отмеченные на вкладке «Отель и места» (${checkedIds.length})`} disabled={checkedIds.length === 0} />
              <Radio value="auto" color="tour" label="Подобрать автоматически — до 20 мест, лучше всего подходящих вашим интересам" />
            </Stack>
          </Radio.Group>
          <TextInput
            type="date"
            label="Дата начала поездки"
            description="Необязательно. С датой маршрут учитывает дни недели, когда места закрыты."
            value={dateFrom}
            onChange={(e) => setDateFrom(e.currentTarget.value)}
            maw={260}
          />
          {!hotelId && (
            <Alert color="amber" variant="light" icon={<IconInfoCircle size={18} />}>
              Отель не выбран — маршрут будет начинаться от центра города.
            </Alert>
          )}
          <ActionError error={build.error} />
          <Group>
            <Button leftSection={<IconRoute size={18} />} onClick={() => void run()} loading={build.isPending} disabled={source === 'checked' && checkedIds.length === 0}>
              {built ? 'Построить заново' : 'Построить маршрут'}
            </Button>
          </Group>
        </Stack>
      </Card>

      {outdated && (
        <Alert color="amber" variant="light" icon={<IconAlertTriangle size={18} />}>
          Отель, места или дата изменились — постройте маршрут заново, чтобы сохранить актуальный вариант.
        </Alert>
      )}

      {built ? (
        <>
          <RouteView plan={built.plan} hotelName={hotelName} />
          <Card>
            <Stack gap="sm">
              <Text fz="sm">
                В подборку попадут отель, места из маршрута ({scheduledIds(built.plan).length}) и расписание по дням.
              </Text>
              <ActionError error={saveError} />
              <Group>
                <Button
                  size="md"
                  leftSection={<IconBookmarkPlus size={18} />}
                  loading={saving}
                  disabled={outdated}
                  onClick={() => void onSave({ route: built.raw, attraction_ids: scheduledIds(built.plan) })}
                >
                  Сохранить подборку с маршрутом
                </Button>
              </Group>
            </Stack>
          </Card>
        </>
      ) : (
        !build.isPending && (
          <EmptyState
            icon={<IconRoute size={34} />}
            title="Маршрут ещё не построен"
            description="Выберите, какие места включить, и нажмите «Построить маршрут»."
          />
        )
      )}
    </Stack>
  );
}
