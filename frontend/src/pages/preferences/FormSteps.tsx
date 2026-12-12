import type { ReactNode } from 'react';
import {
  Badge,
  Card,
  Chip,
  Group,
  MultiSelect,
  NumberInput,
  SegmentedControl,
  Select,
  SimpleGrid,
  Stack,
  Switch,
  Text,
  Textarea,
  TextInput,
  Title,
  Alert,
} from '@mantine/core';
import { IconAlertTriangle, IconSparkles } from '@tabler/icons-react';
import { Controller, useFormContext, useWatch } from 'react-hook-form';
import { useCountries } from '../../api/queries/catalog';
import type { ProfileInput } from '../../api/types';
import { WeightInput } from '../../components/WeightInput';
import { CITY_CRITERIA, HOTEL_CRITERIA, type CriterionInfo } from '../../data/criteria';
import { AMENITIES, ATTRACTION_CATEGORIES, CLIMATES } from '../../data/reference';
import { formatTravelers, monthName } from '../../utils/format';

/** Пометка «из описания» у полей, заполненных по свободному тексту. */
export function FromText({ show }: { show: boolean }) {
  if (!show) return null;
  return (
    <Badge size="sm" variant="light" color="tour" tt="none" leftSection={<IconSparkles size={12} />} ml={6}>
      из описания
    </Badge>
  );
}

function LabelWithMark({ children, mark }: { children: ReactNode; mark: boolean }) {
  return (
    <span style={{ display: 'inline-flex', alignItems: 'center' }}>
      {children}
      <FromText show={mark} />
    </span>
  );
}

function StepTitle({ title, text }: { title: string; text: string }) {
  return (
    <Stack gap={4} mb="md">
      <Title order={2}>{title}</Title>
      <Text c="dimmed">{text}</Text>
    </Stack>
  );
}

const MONTH_OPTIONS = Array.from({ length: 12 }, (_, i) => ({ value: String(i + 1), label: monthName(i + 1, 'nominative', true) }));

function toNum(v: string | number): number | null {
  if (v === '' || v === null) return null;
  const n = typeof v === 'number' ? v : Number(v);
  return Number.isFinite(n) ? n : null;
}

export function ConstraintsStep({ marked }: { marked: (path: string) => boolean }) {
  const { control, register, formState } = useFormContext<ProfileInput>();
  const errors = formState.errors;
  const countries = useCountries();
  const [adults, children] = useWatch({ control, name: ['constraints.adults', 'constraints.children'] });

  return (
    <Stack gap="lg">
      <StepTitle title="Ограничения поездки" text="Жёсткие условия: города, которые им не соответствуют, будут исключены ещё до оценки." />
      <TextInput label="Название профиля" {...register('name')} error={errors.name?.message} maw={420} />
      <SimpleGrid cols={{ base: 1, sm: 2, md: 4 }} spacing="md">
        <Controller
          control={control}
          name="constraints.month"
          render={({ field, fieldState }) => (
            <Select
              label={<LabelWithMark mark={marked('constraints.month')}>Месяц поездки</LabelWithMark>}
              data={MONTH_OPTIONS}
              value={field.value ? String(field.value) : null}
              onChange={(v) => field.onChange(v ? Number(v) : undefined)}
              allowDeselect={false}
              error={fieldState.error?.message}
              withAsterisk
            />
          )}
        />
        <Controller
          control={control}
          name="constraints.nights"
          render={({ field, fieldState }) => (
            <NumberInput
              label={<LabelWithMark mark={marked('constraints.nights')}>Ночей</LabelWithMark>}
              min={1}
              max={30}
              allowDecimal={false}
              value={field.value ?? ''}
              onChange={(v) => field.onChange(toNum(v))}
              error={fieldState.error?.message}
              withAsterisk
            />
          )}
        />
        <Controller
          control={control}
          name="constraints.adults"
          render={({ field, fieldState }) => (
            <NumberInput
              label={<LabelWithMark mark={marked('constraints.adults')}>Взрослых</LabelWithMark>}
              min={1}
              max={10}
              allowDecimal={false}
              value={field.value ?? ''}
              onChange={(v) => field.onChange(toNum(v))}
              error={fieldState.error?.message}
              withAsterisk
            />
          )}
        />
        <Controller
          control={control}
          name="constraints.children"
          render={({ field, fieldState }) => (
            <NumberInput
              label={<LabelWithMark mark={marked('constraints.children')}>Детей</LabelWithMark>}
              min={0}
              max={10}
              allowDecimal={false}
              value={field.value ?? ''}
              onChange={(v) => field.onChange(toNum(v) ?? 0)}
              error={fieldState.error?.message}
            />
          )}
        />
      </SimpleGrid>
      {typeof adults === 'number' && adults > 0 && (
        <Text fz="sm" c="dimmed" mt={-8}>
          Состав группы: {formatTravelers(adults, typeof children === 'number' ? children : 0)}
        </Text>
      )}

      <SimpleGrid cols={{ base: 1, sm: 2 }} spacing="md">
        <Controller
          control={control}
          name="constraints.budget_byn"
          render={({ field, fieldState }) => (
            <NumberInput
              label={<LabelWithMark mark={marked('constraints.budget_byn')}>Бюджет на всю группу, {'\uE000'}</LabelWithMark>}
              description="Перелёт, проживание и расходы на месте. Пусто — без ограничения"
              placeholder="Не ограничен"
              min={300}
              max={300000}
              step={100}
              thousandSeparator=" "
              allowDecimal={false}
              value={field.value ?? ''}
              onChange={(v) => field.onChange(toNum(v))}
              error={fieldState.error?.message}
            />
          )}
        />
        <Controller
          control={control}
          name="constraints.max_flight_hours"
          render={({ field, fieldState }) => (
            <NumberInput
              label={<LabelWithMark mark={marked('constraints.max_flight_hours')}>Перелёт не дольше, ч</LabelWithMark>}
              description="В одну сторону из Минска, с пересадками. Пусто — без ограничения"
              placeholder="Не ограничено"
              min={1}
              max={24}
              step={0.5}
              decimalScale={1}
              decimalSeparator=","
              value={field.value ?? ''}
              onChange={(v) => field.onChange(toNum(v))}
              error={fieldState.error?.message}
            />
          )}
        />
      </SimpleGrid>

      <Controller
        control={control}
        name="constraints.preferred_climate"
        render={({ field }) => (
          <Stack gap={6}>
            <Text fw={600} fz="sm">
              <LabelWithMark mark={marked('constraints.preferred_climate')}>Желаемый климат</LabelWithMark>
            </Text>
            <SegmentedControl
              fullWidth
              color="tour"
              value={field.value ?? 'any'}
              onChange={(v) => field.onChange(v === 'any' ? null : v)}
              data={[
                { value: 'any', label: 'Любой' },
                ...CLIMATES.map((c) => ({ value: c.code, label: `${c.name} ${c.min_temp_c}…${c.max_temp_c} °C` })),
              ]}
              styles={{ label: { whiteSpace: 'normal', lineHeight: 1.25, paddingBlock: 6 } }}
            />
            <Text fz="xs" c="dimmed">
              Если не выбран, климат оценивается как «Тепло» (21…27 °C).
            </Text>
          </Stack>
        )}
      />

      <Controller
        control={control}
        name="constraints.visa_free_only"
        render={({ field }) => (
          <Switch
            color="tour"
            checked={field.value}
            onChange={(e) => field.onChange(e.currentTarget.checked)}
            label={<LabelWithMark mark={marked('constraints.visa_free_only')}>Только страны без визы или с визой по прибытии</LabelWithMark>}
            description="Страны с электронной визой и визой в консульстве будут исключены"
          />
        )}
      />

      <Controller
        control={control}
        name="constraints.excluded_country_ids"
        render={({ field }) => (
          <MultiSelect
            label="Исключить страны"
            placeholder={field.value.length ? undefined : 'Не исключать'}
            searchable
            clearable
            nothingFoundMessage="Страна не найдена"
            data={(countries.data ?? []).map((c) => ({ value: String(c.id), label: c.name }))}
            value={field.value.map(String)}
            onChange={(v) => field.onChange(v.map(Number))}
            disabled={countries.isError}
            description={countries.isError ? 'Список стран не загрузился' : undefined}
          />
        )}
      />
    </Stack>
  );
}

function WeightsList({
  criteria,
  prefix,
  marked,
}: {
  criteria: CriterionInfo[];
  prefix: 'weights' | 'hotel.weights';
  marked: (path: string) => boolean;
}) {
  const { control, formState } = useFormContext<ProfileInput>();
  const rootError =
    prefix === 'weights'
      ? (formState.errors.weights as { message?: string } | undefined)?.message
      : (formState.errors.hotel?.weights as { message?: string } | undefined)?.message;
  return (
    <Stack gap={0}>
      {rootError && (
        <Alert color="red" variant="light" icon={<IconAlertTriangle size={18} />} mb="sm">
          {rootError}
        </Alert>
      )}
      {criteria.map((c) => (
        <Controller
          key={c.code}
          control={control}
          name={`${prefix}.${c.code}` as `weights.${string}`}
          render={({ field }) => (
            <WeightInput
              label={c.name}
              description={c.description}
              value={typeof field.value === 'number' ? field.value : 0}
              onChange={field.onChange}
              fromText={marked(`${prefix}.${c.code}`)}
            />
          )}
        />
      ))}
    </Stack>
  );
}

export function WeightsStep({ marked }: { marked: (path: string) => boolean }) {
  return (
    <Stack gap="md">
      <StepTitle
        title="Важность критериев"
        text="Оцените, насколько каждый критерий важен для выбора направления: 0 — не учитывать, 5 — решающее значение."
      />
      <WeightsList criteria={CITY_CRITERIA} prefix="weights" marked={marked} />
    </Stack>
  );
}

export function InterestsStep({ marked }: { marked: (path: string) => boolean }) {
  const { control, register, formState } = useFormContext<ProfileInput>();
  const text = useWatch({ control, name: 'interests_text' }) ?? '';
  return (
    <Stack gap="lg">
      <StepTitle
        title="Интересы"
        text="По этому описанию интеллектуальный сервис найдёт города и достопримечательности, близкие вам по смыслу."
      />
      <Textarea
        label={<LabelWithMark mark={marked('interests_text')}>Что вам интересно</LabelWithMark>}
        placeholder="Например: старинная архитектура, уличная еда, смотровые площадки, аквапарк для детей"
        autosize
        minRows={3}
        maxLength={1000}
        {...register('interests_text')}
        error={formState.errors.interests_text?.message}
        description={`${text.length} / 1000`}
      />
      <Controller
        control={control}
        name="interest_categories"
        render={({ field }) => (
          <Stack gap={6}>
            <Text fw={600} fz="sm">
              <LabelWithMark mark={marked('interest_categories')}>Категории интересов</LabelWithMark>
            </Text>
            <Chip.Group multiple value={field.value} onChange={field.onChange}>
              <Group gap="xs">
                {ATTRACTION_CATEGORIES.map((c) => (
                  <Chip key={c.code} value={c.code} color="tour" variant="light">
                    {c.name}
                  </Chip>
                ))}
              </Group>
            </Chip.Group>
            <Text fz="xs" c="dimmed">
              Категории учитываются при подборе достопримечательностей и, если текст интересов пуст, — при оценке соответствия
              городов.
            </Text>
          </Stack>
        )}
      />
    </Stack>
  );
}

export function HotelStep({ marked }: { marked: (path: string) => boolean }) {
  const { control } = useFormContext<ProfileInput>();
  return (
    <Stack gap="lg">
      <StepTitle title="Отель" text="Эти настройки используются для ранжирования отелей внутри выбранного города." />
      <Card withBorder shadow="none">
        <Stack gap="md">
          <Controller
            control={control}
            name="hotel.min_stars"
            render={({ field }) => (
              <Stack gap={6}>
                <Text fw={600} fz="sm">
                  <LabelWithMark mark={marked('hotel.min_stars')}>Минимальная звёздность</LabelWithMark>
                </Text>
                <SegmentedControl
                  color="tour"
                  value={field.value ? String(field.value) : 'any'}
                  onChange={(v) => field.onChange(v === 'any' ? null : Number(v))}
                  data={[{ value: 'any', label: 'Любая' }, ...[1, 2, 3, 4, 5].map((s) => ({ value: String(s), label: `от ${s}★` }))]}
                />
              </Stack>
            )}
          />
          <Controller
            control={control}
            name="hotel.amenities"
            render={({ field }) => (
              <Stack gap={6}>
                <Text fw={600} fz="sm">
                  <LabelWithMark mark={marked('hotel.amenities')}>Желаемые удобства</LabelWithMark>
                </Text>
                <Chip.Group multiple value={field.value} onChange={field.onChange}>
                  <Group gap="xs">
                    {AMENITIES.map((a) => (
                      <Chip key={a.code} value={a.code} color="tour" variant="light">
                        {a.name}
                      </Chip>
                    ))}
                  </Group>
                </Chip.Group>
              </Stack>
            )}
          />
        </Stack>
      </Card>
      <Title order={3}>Важность характеристик отеля</Title>
      <WeightsList criteria={HOTEL_CRITERIA} prefix="hotel.weights" marked={marked} />
    </Stack>
  );
}
