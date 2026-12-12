import { useState } from 'react';
import { Alert, Box, Button, Group, NumberInput, Select, SimpleGrid, Slider, Stack, Table, Tabs, Text, TextInput, Textarea } from '@mantine/core';
import { notifications } from '@mantine/notifications';
import { IconChartBar, IconCloudRain, IconInfoCircle, IconListDetails } from '@tabler/icons-react';
import { zodResolver } from '@hookform/resolvers/zod';
import { Controller, useForm, useWatch } from 'react-hook-form';
import { z } from 'zod';
import { useKbCity, useKbCountries, useSaveCity, useSaveClimate, useSaveScores } from '../../api/queries/kb';
import type { CityDetail, ClimateMonth } from '../../api/types';
import { ActionError, ErrorState, LoadingState } from '../../components/states';
import { EXPERT_CRITERIA } from '../../data/criteria';
import { monthName } from '../../utils/format';
import { applyServerErrors } from '../../utils/forms';
import { OsmLookupSlot } from '../../features/slots';

const num = (msg: string) => z.number({ error: msg });

const citySchema = z.object({
  country_id: num('Выберите страну'),
  name: z.string().trim().min(1, 'Укажите название').max(100),
  latitude: num('Укажите широту').min(-90, 'От −90 до 90').max(90, 'От −90 до 90'),
  longitude: num('Укажите долготу').min(-180, 'От −180 до 180').max(180, 'От −180 до 180'),
  description: z.string().max(5000, 'Не более 5000 символов'),
  avg_daily_cost_byn: num('Укажите расходы').positive('Больше 0'),
  flight_price_byn: num('Укажите цену перелёта').min(0, 'Не меньше 0'),
  flight_hours: num('Укажите время перелёта').positive('Больше 0').max(48, 'Не более 48 ч'),
});
type CityForm = z.infer<typeof citySchema>;

type NumField = keyof Omit<CityForm, 'name' | 'description'>;

function MainForm({ city, onSaved }: { city: CityDetail | null; onSaved: (id: number) => void }) {
  const countries = useKbCountries(false);
  const save = useSaveCity();
  const form = useForm<CityForm>({
    resolver: zodResolver(citySchema),
    defaultValues: city
      ? {
          country_id: city.country.id,
          name: city.name,
          latitude: city.latitude,
          longitude: city.longitude,
          description: city.description ?? '',
          avg_daily_cost_byn: city.avg_daily_cost_byn,
          flight_price_byn: city.flight_price_byn,
          flight_hours: city.flight_hours,
        }
      : { name: '', description: '' },
  });
  const [watchName, watchCountry] = useWatch({ control: form.control, name: ['name', 'country_id'] });
  const countryName = (countries.data ?? []).find((c) => c.id === watchCountry)?.name;
  const onSubmit = form.handleSubmit(async (values) => {
    try {
      const saved = await save.mutateAsync({ id: city?.id ?? null, input: values });
      notifications.show({ color: 'green', title: city ? 'Город сохранён' : 'Город добавлен', message: values.name });
      onSaved(saved?.id ?? city?.id ?? 0);
    } catch (e) {
      applyServerErrors(e, form.setError, Object.keys(citySchema.shape));
    }
  });

  const numberField = (name: NumField, label: string, props: Record<string, unknown> = {}) => (
    <Controller
      control={form.control}
      name={name}
      render={({ field, fieldState }) => (
        <NumberInput
          label={label}
          withAsterisk
          decimalSeparator=","
          value={field.value ?? ''}
          onChange={(v) => field.onChange(v === '' ? undefined : Number(v))}
          onBlur={field.onBlur}
          error={fieldState.error?.message}
          {...props}
        />
      )}
    />
  );

  return (
    <form onSubmit={onSubmit} noValidate>
      <Stack gap="md">
        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          <Controller
            control={form.control}
            name="country_id"
            render={({ field, fieldState }) => (
              <Select
                label="Страна"
                withAsterisk
                searchable
                data={(countries.data ?? []).map((c) => ({ value: String(c.id), label: c.name }))}
                value={field.value ? String(field.value) : null}
                onChange={(v) => field.onChange(v ? Number(v) : undefined)}
                error={fieldState.error?.message}
              />
            )}
          />
          <TextInput label="Название" withAsterisk {...form.register('name')} error={form.formState.errors.name?.message} />
          {numberField('latitude', 'Широта', { decimalScale: 6, min: -90, max: 90 })}
          {numberField('longitude', 'Долгота', { decimalScale: 6, min: -180, max: 180 })}
          {numberField('avg_daily_cost_byn', 'Расходы в день на взрослого, \uE000', { decimalScale: 2, min: 0 })}
          {numberField('flight_price_byn', 'Перелёт туда-обратно на взрослого, \uE000', { decimalScale: 2, min: 0 })}
          {numberField('flight_hours', 'Время перелёта из Минска, ч', { decimalScale: 1, min: 0, step: 0.5 })}
        </SimpleGrid>
        <OsmLookupSlot
          query={[watchName, countryName].filter(Boolean).join(', ')}
          onPick={(c) => {
            if (!form.getValues('name')?.trim()) form.setValue('name', c.name, { shouldDirty: true });
            form.setValue('latitude', c.lat, { shouldDirty: true, shouldValidate: true });
            form.setValue('longitude', c.lon, { shouldDirty: true, shouldValidate: true });
          }}
        />
        <Textarea label="Описание" autosize minRows={4} maxRows={12} {...form.register('description')} error={form.formState.errors.description?.message} />
        <ActionError error={save.error} />
        <Group justify="flex-end">
          <Button type="submit" loading={save.isPending}>
            {city ? 'Сохранить' : 'Создать город'}
          </Button>
        </Group>
      </Stack>
    </form>
  );
}

type ClimateRow = { month: number; avg_temp_c: number | ''; precipitation_mm: number | ''; sea_temp_c: number | '' };

function ClimateEditor({ city }: { city: CityDetail }) {
  const save = useSaveClimate();
  const [rows, setRows] = useState<ClimateRow[]>(() =>
    Array.from({ length: 12 }, (_, i) => {
      const c = city.climate.find((x) => x.month === i + 1);
      return { month: i + 1, avg_temp_c: c?.avg_temp_c ?? '', precipitation_mm: c?.precipitation_mm ?? '', sea_temp_c: c?.sea_temp_c ?? '' };
    }),
  );
  const [error, setError] = useState<string | null>(null);
  const set = (i: number, key: keyof Omit<ClimateRow, 'month'>, v: string | number) =>
    setRows((r) => r.map((row, j) => (j === i ? { ...row, [key]: v === '' ? '' : Number(v) } : row)));

  const submit = async () => {
    setError(null);
    const missing = rows.filter((r) => r.avg_temp_c === '' || r.precipitation_mm === '');
    if (missing.length) {
      setError(`Заполните температуру воздуха и осадки за все 12 месяцев (не заполнено: ${missing.map((m) => monthName(m.month, 'short')).join(', ')}).`);
      return;
    }
    if (rows.some((r) => typeof r.precipitation_mm === 'number' && r.precipitation_mm < 0)) {
      setError('Осадки не могут быть отрицательными.');
      return;
    }
    const climate: ClimateMonth[] = rows.map((r) => ({
      month: r.month,
      avg_temp_c: Number(r.avg_temp_c),
      precipitation_mm: Number(r.precipitation_mm),
      sea_temp_c: r.sea_temp_c === '' ? null : Number(r.sea_temp_c),
    }));
    try {
      await save.mutateAsync({ cityId: city.id, climate });
      notifications.show({ color: 'green', title: 'Климат сохранён', message: city.name });
    } catch {
      /* показывается ниже */
    }
  };

  return (
    <Stack gap="md">
      <Text fz="sm" c="dimmed">
        Средние значения за месяц. Температура моря необязательна: оставьте пустой для городов без моря.
      </Text>
      <Box className="table-scroll">
        <Table withTableBorder verticalSpacing={4} miw={520}>
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Месяц</Table.Th>
              <Table.Th>Воздух, °C *</Table.Th>
              <Table.Th>Осадки, мм *</Table.Th>
              <Table.Th>Море, °C</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {rows.map((r, i) => (
              <Table.Tr key={r.month}>
                <Table.Td fw={600}>{monthName(r.month, 'nominative', true)}</Table.Td>
                <Table.Td>
                  <NumberInput size="xs" decimalScale={1} decimalSeparator="," value={r.avg_temp_c} onChange={(v) => set(i, 'avg_temp_c', v)} aria-label={`Температура воздуха, ${monthName(r.month)}`} />
                </Table.Td>
                <Table.Td>
                  <NumberInput size="xs" decimalScale={1} decimalSeparator="," min={0} value={r.precipitation_mm} onChange={(v) => set(i, 'precipitation_mm', v)} aria-label={`Осадки, ${monthName(r.month)}`} />
                </Table.Td>
                <Table.Td>
                  <NumberInput size="xs" decimalScale={1} decimalSeparator="," value={r.sea_temp_c} onChange={(v) => set(i, 'sea_temp_c', v)} aria-label={`Температура моря, ${monthName(r.month)}`} placeholder="—" />
                </Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Box>
      {error && (
        <Alert color="red" variant="light">
          {error}
        </Alert>
      )}
      <ActionError error={save.error} />
      <Group justify="flex-end">
        <Button onClick={() => void submit()} loading={save.isPending}>
          Сохранить климат
        </Button>
      </Group>
    </Stack>
  );
}

function ScoresEditor({ city }: { city: CityDetail }) {
  const save = useSaveScores();
  const [values, setValues] = useState<Record<string, number>>(() =>
    Object.fromEntries(EXPERT_CRITERIA.map((c) => [c.code, city.scores.find((s) => s.criterion_code === c.code)?.value ?? 0])),
  );
  const submit = async () => {
    try {
      await save.mutateAsync({ cityId: city.id, scores: EXPERT_CRITERIA.map((c) => ({ criterion_code: c.code, value: values[c.code] })) });
      notifications.show({ color: 'green', title: 'Оценки сохранены', message: city.name });
    } catch {
      /* показывается ниже */
    }
  };
  return (
    <Stack gap="md">
      <Text fz="sm" c="dimmed">
        Экспертная оценка 0–10 с шагом 0,5. Пляжный отдых при расчёте дополнительно корректируется на температуру моря.
      </Text>
      {EXPERT_CRITERIA.map((c) => (
        <Group key={c.code} gap="md" wrap="nowrap" align="center">
          <Stack gap={0} w={{ base: 140, sm: 220 }} style={{ flexShrink: 0 }}>
            <Text fw={700} fz="sm">
              {c.name}
            </Text>
            <Text fz="xs" c="dimmed" lineClamp={2} visibleFrom="sm">
              {c.description}
            </Text>
          </Stack>
          <Slider
            style={{ flex: 1 }}
            color="amber"
            min={0}
            max={10}
            step={0.5}
            value={values[c.code]}
            onChange={(v) => setValues((s) => ({ ...s, [c.code]: v }))}
            marks={[{ value: 0, label: '0' }, { value: 5, label: '5' }, { value: 10, label: '10' }]}
            label={(v) => String(v).replace('.', ',')}
            aria-label={c.name}
            mb="md"
          />
          <NumberInput
            w={80}
            size="xs"
            min={0}
            max={10}
            step={0.5}
            decimalScale={1}
            decimalSeparator=","
            clampBehavior="strict"
            value={values[c.code]}
            onChange={(v) => setValues((s) => ({ ...s, [c.code]: v === '' ? 0 : Number(v) }))}
            aria-label={`${c.name}, значение`}
          />
        </Group>
      ))}
      <ActionError error={save.error} />
      <Group justify="flex-end">
        <Button onClick={() => void submit()} loading={save.isPending}>
          Сохранить оценки
        </Button>
      </Group>
    </Stack>
  );
}

/** Редактор города: основные поля, климат (12 месяцев), экспертные оценки. */
export function CityEditor({ id, onCreated }: { id: number | null; onCreated: (id: number) => void }) {
  const city = useKbCity(id);
  const [tab, setTab] = useState<string | null>('main');

  if (id === null) {
    return (
      <Stack gap="md">
        <Alert color="amber" variant="light" icon={<IconInfoCircle size={18} />}>
          Климат и экспертные оценки можно заполнить после создания города.
        </Alert>
        <MainForm city={null} onSaved={onCreated} />
      </Stack>
    );
  }
  if (city.isPending) return <LoadingState />;
  if (city.isError) return <ErrorState error={city.error} onRetry={() => void city.refetch()} />;

  return (
    <Tabs value={tab} onChange={setTab} keepMounted={false}>
      <Tabs.List mb="md">
        <Tabs.Tab value="main" leftSection={<IconListDetails size={16} />}>
          Основное
        </Tabs.Tab>
        <Tabs.Tab value="climate" leftSection={<IconCloudRain size={16} />}>
          Климат
        </Tabs.Tab>
        <Tabs.Tab value="scores" leftSection={<IconChartBar size={16} />}>
          Оценки
        </Tabs.Tab>
      </Tabs.List>
      <Tabs.Panel value="main">
        <MainForm key={city.dataUpdatedAt} city={city.data} onSaved={() => undefined} />
      </Tabs.Panel>
      <Tabs.Panel value="climate">
        <ClimateEditor key={city.dataUpdatedAt} city={city.data} />
      </Tabs.Panel>
      <Tabs.Panel value="scores">
        <ScoresEditor key={city.dataUpdatedAt} city={city.data} />
      </Tabs.Panel>
    </Tabs>
  );
}
