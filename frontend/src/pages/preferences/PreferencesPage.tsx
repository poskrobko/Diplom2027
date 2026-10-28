import { useEffect, useMemo, useState } from 'react';
import { Alert, Button, Card, Group, Stack, Stepper, Text } from '@mantine/core';
import { notifications } from '@mantine/notifications';
import {
  IconAdjustments,
  IconArrowLeft,
  IconArrowRight,
  IconBed,
  IconHeart,
  IconInfoCircle,
  IconMessage2,
  IconSearch,
  IconScale,
} from '@tabler/icons-react';
import { zodResolver } from '@hookform/resolvers/zod';
import { FormProvider, useForm, type FieldErrors, type Resolver } from 'react-hook-form';
import { useNavigate, useParams } from 'react-router';
import { ApiError, errorText } from '../../api/client';
import { useHealth } from '../../api/queries/config';
import { useProfile, useProfiles, useSaveProfile } from '../../api/queries/profiles';
import { useCreateRun } from '../../api/queries/recommendations';
import type { ParseResult, ProfileDiploma, ProfileInput, WeightMode } from '../../api/types';
import { PageHeader } from '../../components/PageHeader';
import { ActionError, ErrorState, LoadingState } from '../../components/states';
import { applyDraft, defaultProfile, normalizeProfile } from '../../utils/profile';
import { ConstraintsStep, HotelStep, InterestsStep, WeightsStep } from './FormSteps';
import { profileSchema, STEP_FIELDS, stepOfPath } from './schema';
import { TextStep } from './TextStep';
import { formatDateTime } from '../../utils/format';
import { useAppConfig } from '../../config/ConfigContext';
import { WeightStepSlot } from '../../features/slots';
import { methodName } from '../../features/methods/agreement';

const LAST_STEP = 4;

/** Первый путь с ошибкой в дереве ошибок react-hook-form. */
function firstErrorPath(errors: FieldErrors, prefix = ''): string | null {
  for (const [key, value] of Object.entries(errors)) {
    if (!value) continue;
    const path = prefix ? `${prefix}.${key}` : key;
    if (typeof value === 'object' && 'message' in value && value.message) return path;
    if (typeof value === 'object') {
      const nested = firstErrorPath(value as FieldErrors, path);
      if (nested) return nested;
    }
  }
  return null;
}

export function PreferencesPage() {
  // /preferences/:id и /preferences/new — только в дипломной редакции (флаг multi_profiles).
  const idParam = useParams().id;
  const { isEnabled } = useAppConfig();
  const multi = isEnabled('multi_profiles');
  const profiles = useProfiles();
  // В курсовой у туриста один профиль: редактируется первый существующий.
  // При нескольких профилях без явного выбора открывается последний изменённый.
  const list = profiles.data ?? [];
  const latest = multi && list.length > 1 ? [...list].sort((a, b) => b.updated_at.localeCompare(a.updated_at))[0] : list[0];
  const profileId =
    idParam === 'new' ? null : idParam !== undefined ? (Number.isFinite(Number(idParam)) ? Number(idParam) : null) : latest ? latest.id : null;
  const profile = useProfile(profileId);

  if (profiles.isPending || (profileId !== null && profile.isPending)) return <LoadingState />;
  if (profiles.isError) return <ErrorState error={profiles.error} onRetry={() => void profiles.refetch()} />;
  if (profile.isError) return <ErrorState error={profile.error} onRetry={() => void profile.refetch()} />;
  return <PreferencesWizard key={idParam ?? 'default'} profile={profileId !== null ? (profile.data ?? null) : null} multi={multi} />;
}

function PreferencesWizard({ profile, multi }: { profile: ProfileDiploma | null; multi: boolean }) {
  const navigate = useNavigate();
  const { config } = useAppConfig();
  const health = useHealth();
  const aiDown = health.data?.ai_service === 'unavailable';

  const [savedId, setSavedId] = useState<number | null>(null);
  const profileId = savedId ?? profile?.id ?? null;
  // Существующий профиль открываем сразу на анкете, новый — с шага «Своими словами».
  const [step, setStep] = useState(profile ? 1 : 0);
  const [recognized, setRecognized] = useState<string[]>([]);
  // При смене шага возвращаемся к началу анкеты.
  useEffect(() => {
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }, [step]);
  const [submitError, setSubmitError] = useState<unknown>(null);
  // Способ задания весов (дипломная редакция, флаг ahp) — переживает переходы между шагами мастера.
  const [weightMode, setWeightMode] = useState<WeightMode | null>(profile?.weight_mode ?? null);

  const form = useForm<ProfileInput>({
    resolver: zodResolver(profileSchema) as Resolver<ProfileInput>,
    defaultValues: profile ? normalizeProfile(profile) : defaultProfile(),
    mode: 'onTouched',
  });

  const save = useSaveProfile();
  const run = useCreateRun();
  const busy = save.isPending || run.isPending;

  const marked = useMemo(() => {
    const set = new Set(recognized);
    return (path: string) => set.has(path);
  }, [recognized]);

  const applyParse = (result: ParseResult) => {
    form.reset(applyDraft(form.getValues(), result.draft, result.recognized), { keepDefaultValues: true });
    setRecognized(result.recognized);
    notifications.show({
      color: 'green',
      title: 'Описание применено к анкете',
      message: 'Поля, заполненные по тексту, отмечены пометкой «из описания». Проверьте их на следующих шагах.',
    });
    setStep(1);
  };

  const goNext = async () => {
    const fields = STEP_FIELDS[step as keyof typeof STEP_FIELDS];
    if (fields) {
      const ok = await form.trigger(fields as unknown as Parameters<typeof form.trigger>[0]);
      if (!ok) return;
    }
    setStep((s) => Math.min(LAST_STEP, s + 1));
  };

  /** Сохраняет новый профиль (нужно для попарных сравнений МАИ, которые хранятся на сервере). */
  const ensureProfile = async (): Promise<number | null> => {
    if (profileId !== null) return profileId;
    const ok = await form.trigger();
    if (!ok) {
      notifications.show({
        color: 'red',
        title: 'Проверьте анкету',
        message: 'Для попарных сравнений профиль нужно сохранить — исправьте отмеченные поля.',
      });
      return null;
    }
    try {
      const saved = await save.mutateAsync({ id: null, input: form.getValues() });
      setSavedId(saved.id);
      form.reset(normalizeProfile(saved));
      notifications.show({ color: 'green', title: 'Профиль сохранён', message: saved.name });
      return saved.id;
    } catch (e) {
      setSubmitError(e);
      return null;
    }
  };

  const onInvalid = (errors: FieldErrors<ProfileInput>) => {
    const path = firstErrorPath(errors as FieldErrors);
    if (path) setStep(stepOfPath(path));
  };

  const onSubmit = form.handleSubmit(async (values) => {
    setSubmitError(null);
    let saved;
    try {
      saved = await save.mutateAsync({ id: profileId, input: values });
      setSavedId(saved.id);
      form.reset(normalizeProfile(saved));
    } catch (e) {
      if (e instanceof ApiError && e.fields) {
        let first: string | null = null;
        for (const [path, message] of Object.entries(e.fields)) {
          form.setError(path as never, { type: 'server', message });
          first ??= path;
        }
        if (first) setStep(stepOfPath(first));
      }
      setSubmitError(e);
      return;
    }
    try {
      const result = await run.mutateAsync(saved.id);
      navigate(`/results/${result.run_id}`);
    } catch (e) {
      notifications.show({ color: 'green', title: 'Профиль сохранён', message: 'Предпочтения сохранены, но подбор выполнить не удалось.' });
      setSubmitError(e);
    }
  }, onInvalid);

  const stepIcons = [IconMessage2, IconAdjustments, IconScale, IconHeart, IconBed];

  return (
    <>
      <PageHeader
        title="Мастер предпочтений"
        subtitle={
          profileId
            ? multi && profile
              ? `Вы редактируете профиль «${profile.name}» (изменён ${formatDateTime(profile.updated_at)}). Другие профили — в разделе «Мои профили».`
              : `Вы редактируете свой профиль${profile ? ` (изменён ${formatDateTime(profile.updated_at)})` : ''}. После сохранения система подберёт направления.`
            : 'Расскажите, какой должна быть поездка, — система подберёт подходящие направления.'
        }
      />
      <FormProvider {...form}>
        <form onSubmit={onSubmit} noValidate>
          <Card p={{ base: 'md', sm: 'xl' }}>
            <Stepper
              active={step}
              onStepClick={setStep}
              allowNextStepsSelect={false}
              color="tour"
              size="sm"
              iconSize={36}
              mb="xl"
              styles={{ steps: { flexWrap: 'wrap', rowGap: 12 }, stepLabel: { fontWeight: 700 } }}
            >
              {['Своими словами', 'Ограничения', 'Важность', 'Интересы', 'Отель'].map((label, i) => {
                const Icon = stepIcons[i];
                return <Stepper.Step key={label} label={label} description={i === 0 ? 'необязательно' : undefined} icon={<Icon size={18} />} />;
              })}
            </Stepper>

            {step === 0 && <TextStep aiDown={aiDown} onApply={applyParse} onSkip={() => setStep(1)} />}
            {step === 1 && <ConstraintsStep marked={marked} />}
            {step === 2 && (
              <WeightStepSlot
                profileId={profileId}
                initialMode={weightMode}
                onModeChange={setWeightMode}
                ensureProfile={ensureProfile}
                direct={<WeightsStep marked={marked} />}
              />
            )}
            {step === 3 && <InterestsStep marked={marked} />}
            {step === 4 && <HotelStep marked={marked} />}

            {step > 0 && (
              <Stack gap="md" mt="xl">
                {submitError !== null && (
                  submitError instanceof ApiError && submitError.status === 503 ? (
                    <Alert color="amber" variant="light" icon={<IconInfoCircle size={20} />} title="Подбор временно недоступен">
                      {errorText(submitError)}. Профиль сохранён — повторите попытку позже.
                    </Alert>
                  ) : (
                    <ActionError error={submitError} />
                  )
                )}
                <Group justify="space-between">
                  <Button variant="default" leftSection={<IconArrowLeft size={18} />} onClick={() => setStep((s) => Math.max(0, s - 1))} disabled={busy}>
                    Назад
                  </Button>
                  <Group gap="sm">
                    {step < LAST_STEP && profileId !== null && (
                      <Button type="submit" variant="light" leftSection={<IconSearch size={18} />} loading={busy}>
                        Сохранить и подобрать
                      </Button>
                    )}
                    {step < LAST_STEP ? (
                      <Button rightSection={<IconArrowRight size={18} />} onClick={() => void goNext()} disabled={busy}>
                        Далее
                      </Button>
                    ) : (
                      <Button type="submit" size="md" leftSection={<IconSearch size={18} />} loading={busy}>
                        Сохранить и подобрать
                      </Button>
                    )}
                  </Group>
                </Group>
                {busy && (
                  <Text fz="sm" c="dimmed" ta="right">
                    {save.isPending
                      ? 'Сохраняем профиль…'
                      : config.methods.length > 1
                        ? `Ранжируем направления методами ${config.methods.map((m) => methodName(m)).join(', ')}…`
                        : 'Ранжируем направления методом TOPSIS…'}
                  </Text>
                )}
              </Stack>
            )}
          </Card>
        </form>
      </FormProvider>
    </>
  );
}
