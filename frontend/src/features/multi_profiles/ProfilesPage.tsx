import { useState } from 'react';
import {
  ActionIcon,
  Alert,
  Badge,
  Button,
  Card,
  Drawer,
  Group,
  Menu,
  Modal,
  SimpleGrid,
  Skeleton,
  Stack,
  Text,
  Timeline,
  Title,
  Tooltip,
} from '@mantine/core';
import { notifications } from '@mantine/notifications';
import {
  IconCopy,
  IconDots,
  IconHistory,
  IconInfoCircle,
  IconPencil,
  IconPlus,
  IconRestore,
  IconScale,
  IconSearch,
  IconTrash,
  IconUserCircle,
} from '@tabler/icons-react';
import { Link, useNavigate } from 'react-router';
import { errorText } from '../../api/client';
import { useProfiles } from '../../api/queries/profiles';
import { useCreateRun } from '../../api/queries/recommendations';
import type { ProfileDiploma, ProfileShort } from '../../api/types';
import { PageHeader } from '../../components/PageHeader';
import { ActionError, EmptyState, ErrorState, LoadingState } from '../../components/states';
import { formatDateTime } from '../../utils/format';
import { useQueries } from '@tanstack/react-query';
import { useAppConfig } from '../../config/ConfigContext';
import { ahpQuery } from '../ahp/api';
import { profileSummary } from '../../utils/summary';
import {
  PROFILE_LIMIT,
  useDeleteProfile,
  useDuplicateProfile,
  useProfilesFull,
  useProfileVersion,
  useProfileVersions,
  useRestoreVersion,
  VERSION_REASONS,
} from './api';
import { WeightsRadar } from './WeightsRadar';

function WeightModeBadge({ mode }: { mode?: string }) {
  return mode === 'ahp' ? (
    <Badge variant="light" color="amber" tt="none" leftSection={<IconScale size={12} />}>
      Попарные сравнения (МАИ)
    </Badge>
  ) : (
    <Badge variant="light" color="ink" tt="none">
      Оценки 0–5
    </Badge>
  );
}

function ProfileCard({
  short,
  full,
  onHistory,
  onDelete,
  canDuplicate,
  mode,
}: {
  short: ProfileShort;
  full: ProfileDiploma | undefined;
  /** Способ задания весов; undefined — не показывать (МАИ выключен или ещё загружается). */
  mode?: string;
  onHistory: () => void;
  onDelete: () => void;
  canDuplicate: boolean;
}) {
  const navigate = useNavigate();
  const run = useCreateRun();
  const duplicate = useDuplicateProfile();

  const pick = async () => {
    try {
      const r = await run.mutateAsync(short.id);
      navigate(`/results/${r.run_id}`);
    } catch (e) {
      notifications.show({ color: 'red', title: 'Подбор не выполнен', message: errorText(e) });
    }
  };
  const copy = async () => {
    try {
      const p = await duplicate.mutateAsync(short.id);
      notifications.show({ color: 'green', title: 'Профиль скопирован', message: p.name });
    } catch (e) {
      notifications.show({ color: 'red', title: 'Не удалось скопировать', message: errorText(e) });
    }
  };

  return (
    <Card h="100%">
      <Stack gap="sm" h="100%">
        <Group justify="space-between" align="flex-start" wrap="nowrap">
          <Stack gap={4} style={{ minWidth: 0 }}>
            <Title order={3} lineClamp={2}>
              {short.name}
            </Title>
            <Text fz="sm" c="dimmed">
              {full ? profileSummary(full) : '…'}
            </Text>
          </Stack>
          <Menu position="bottom-end" withinPortal>
            <Menu.Target>
              <ActionIcon variant="subtle" color="ink" aria-label={`Действия с профилем «${short.name}»`}>
                <IconDots size={20} />
              </ActionIcon>
            </Menu.Target>
            <Menu.Dropdown>
              <Menu.Item leftSection={<IconPencil size={16} />} component={Link} to={`/preferences/${short.id}`}>
                Изменить
              </Menu.Item>
              <Menu.Item leftSection={<IconCopy size={16} />} onClick={() => void copy()} disabled={!canDuplicate}>
                Дублировать
              </Menu.Item>
              <Menu.Item leftSection={<IconHistory size={16} />} onClick={onHistory}>
                История изменений
              </Menu.Item>
              <Menu.Divider />
              <Menu.Item color="red" leftSection={<IconTrash size={16} />} onClick={onDelete}>
                Удалить
              </Menu.Item>
            </Menu.Dropdown>
          </Menu>
        </Group>
        <Group gap={6}>
          {mode && <WeightModeBadge mode={mode} />}
          {short.source === 'text' && (
            <Badge variant="light" color="tour" tt="none">
              Из описания
            </Badge>
          )}
        </Group>
        {full ? (
          <WeightsRadar series={[{ key: 'w', name: 'Важность', values: full.weights }]} height={210} />
        ) : (
          <Skeleton height={210} radius="lg" />
        )}
        <Text fz="xs" c="dimmed">
          Изменён {formatDateTime(short.updated_at)}
        </Text>
        <Group gap="xs" mt="auto">
          <Button leftSection={<IconSearch size={18} />} onClick={() => void pick()} loading={run.isPending} style={{ flex: 1 }}>
            Подобрать
          </Button>
          <Button component={Link} to={`/preferences/${short.id}`} variant="light" leftSection={<IconPencil size={18} />}>
            Изменить
          </Button>
        </Group>
      </Stack>
    </Card>
  );
}

function VersionDetails({ profileId, no, current, onRestored }: { profileId: number; no: number; current?: ProfileDiploma; onRestored: () => void }) {
  const version = useProfileVersion(profileId, no);
  const restore = useRestoreVersion();
  if (version.isPending) return <Skeleton height={260} radius="lg" />;
  if (version.isError) return <ErrorState error={version.error} onRetry={() => void version.refetch()} />;
  const v = version.data;
  const snap = v.snapshot ?? v.profile;
  const doRestore = async () => {
    try {
      await restore.mutateAsync({ id: profileId, no });
      notifications.show({ color: 'green', title: 'Версия восстановлена', message: `Профиль возвращён к версии № ${no}` });
      onRestored();
    } catch {
      /* ошибка ниже */
    }
  };
  return (
    <Card withBorder shadow="none">
      <Stack gap="sm">
        <Text fw={700}>Версия № {v.version_no}</Text>
        <Text fz="sm" c="dimmed">
          {profileSummary(snap)}
        </Text>
        <WeightsRadar
          series={[
            { key: 'old', name: `Версия № ${v.version_no}`, values: snap?.weights ?? {}, color: '#2a78d6' },
            ...(current ? [{ key: 'cur', name: 'Сейчас', values: current.weights, color: '#eb6834' }] : []),
          ]}
          height={240}
        />
        <Group gap="md">
          <Group gap={6}>
            <span style={{ width: 12, height: 12, background: '#2a78d6', borderRadius: 3, display: 'inline-block' }} />
            <Text fz="sm">Версия № {v.version_no}</Text>
          </Group>
          {current && (
            <Group gap={6}>
              <span style={{ width: 12, height: 12, background: '#eb6834', borderRadius: 3, display: 'inline-block' }} />
              <Text fz="sm">Текущие веса</Text>
            </Group>
          )}
        </Group>
        <ActionError error={restore.error} />
        <Button leftSection={<IconRestore size={18} />} onClick={() => void doRestore()} loading={restore.isPending}>
          Восстановить эту версию
        </Button>
        <Text fz="xs" c="dimmed">
          Восстановление не удаляет историю: создаётся новая версия с причиной «Восстановление версии».
        </Text>
      </Stack>
    </Card>
  );
}

function HistoryDrawer({ profile, current, onClose }: { profile: ProfileShort | null; current?: ProfileDiploma; onClose: () => void }) {
  const versions = useProfileVersions(profile?.id ?? null);
  const [selected, setSelected] = useState<number | null>(null);
  const list = [...(versions.data ?? [])].sort((a, b) => b.version_no - a.version_no);
  return (
    <Drawer
      opened={profile !== null}
      onClose={onClose}
      position="right"
      size="lg"
      title={<Text fw={700}>История изменений: {profile?.name}</Text>}
    >
      {versions.isPending ? (
        <LoadingState variant="table" count={5} />
      ) : versions.isError ? (
        <ErrorState error={versions.error} onRetry={() => void versions.refetch()} />
      ) : list.length === 0 ? (
        <EmptyState title="Версий пока нет" description="Версия появляется при каждом сохранении профиля." />
      ) : (
        <Stack gap="lg">
          <Text fz="sm" c="dimmed">
            Каждое сохранение профиля, применение рекомендаций и восстановление сохраняется как версия. Выберите версию, чтобы
            сравнить её с текущими весами и при необходимости вернуть.
          </Text>
          <Timeline active={0} bulletSize={22} lineWidth={2} color="tour">
            {list.map((v) => (
              <Timeline.Item
                key={v.version_no}
                title={
                  <Group gap="xs" justify="space-between" wrap="nowrap">
                    <Text fw={700} fz="sm">
                      № {v.version_no} · {VERSION_REASONS[v.reason] ?? v.reason}
                    </Text>
                    <Button size="compact-sm" variant={selected === v.version_no ? 'filled' : 'light'} onClick={() => setSelected(v.version_no)}>
                      {selected === v.version_no ? 'Открыта' : 'Открыть'}
                    </Button>
                  </Group>
                }
              >
                <Text fz="xs" c="dimmed">
                  {formatDateTime(v.created_at)}
                </Text>
                {v.summary && <Text fz="sm">{v.summary}</Text>}
              </Timeline.Item>
            ))}
          </Timeline>
          {selected !== null && profile && (
            <VersionDetails key={selected} profileId={profile.id} no={selected} current={current} onRestored={() => setSelected(null)} />
          )}
        </Stack>
      )}
    </Drawer>
  );
}

/** «Мои профили» (флаг multi_profiles): несколько наборов предпочтений и история их изменений. */
export function ProfilesPage() {
  const profiles = useProfiles();
  const full = useProfilesFull(profiles.data);
  // Способ задания весов хранится вместе с попарными сравнениями (GET /profiles/{id}/ahp).
  const ahpOn = useAppConfig().isEnabled('ahp');
  const modes = useQueries({ queries: (ahpOn ? (profiles.data ?? []) : []).map((p) => ({ ...ahpQuery(p.id), retry: false })) });
  const modeOf = (id: number) => modes[(profiles.data ?? []).findIndex((p) => p.id === id)]?.data?.weightMode;
  const remove = useDeleteProfile();
  const [history, setHistory] = useState<ProfileShort | null>(null);
  const [deleting, setDeleting] = useState<ProfileShort | null>(null);

  const list = profiles.data ?? [];
  const atLimit = list.length >= PROFILE_LIMIT;
  const fullOf = (id: number) => full.find((q) => q.data?.id === id)?.data;

  const doDelete = async () => {
    if (!deleting) return;
    try {
      await remove.mutateAsync(deleting.id);
      notifications.show({ color: 'green', title: 'Профиль удалён', message: deleting.name });
      setDeleting(null);
    } catch {
      /* ошибка в окне */
    }
  };

  const createButton = atLimit ? (
    <Tooltip label={`Можно хранить не более ${PROFILE_LIMIT} профилей — удалите ненужный`} withArrow>
      <span>
        <Button leftSection={<IconPlus size={18} />} disabled>
          Новый профиль
        </Button>
      </span>
    </Tooltip>
  ) : (
    <Button component={Link} to="/preferences/new" leftSection={<IconPlus size={18} />}>
      Новый профиль
    </Button>
  );

  return (
    <>
      <PageHeader
        title="Мои профили"
        subtitle="Разные наборы предпочтений для разных поездок — например, «Море с детьми» и «Городские выходные». Подбор выполняется по выбранному профилю."
        actions={createButton}
      />
      {profiles.isPending ? (
        <LoadingState variant="cards" count={3} />
      ) : profiles.isError ? (
        <ErrorState error={profiles.error} onRetry={() => void profiles.refetch()} />
      ) : list.length === 0 ? (
        <EmptyState
          icon={<IconUserCircle size={34} />}
          title="Профилей пока нет"
          description="Создайте первый профиль: укажите ограничения поездки и важность критериев — и система подберёт направления."
          action={
            <Button component={Link} to="/preferences/new" leftSection={<IconPlus size={18} />}>
              Создать профиль
            </Button>
          }
        />
      ) : (
        <Stack gap="lg">
          <Alert color="amber" variant="light" icon={<IconInfoCircle size={20} />}>
            Профилей: {list.length} из {PROFILE_LIMIT}. Радар показывает важность критериев города: чем дальше точка от центра,
            тем важнее критерий (0–5).
          </Alert>
          <SimpleGrid cols={{ base: 1, sm: 2, lg: 3 }} spacing="lg">
            {list.map((p) => (
              <ProfileCard
                key={p.id}
                short={p}
                full={fullOf(p.id)}
                onHistory={() => setHistory(p)}
                onDelete={() => setDeleting(p)}
                canDuplicate={!atLimit}
                mode={ahpOn ? (modeOf(p.id) ?? fullOf(p.id)?.weight_mode) : undefined}
              />
            ))}
          </SimpleGrid>
        </Stack>
      )}
      <HistoryDrawer key={history?.id ?? 'none'} profile={history} current={history ? fullOf(history.id) : undefined} onClose={() => setHistory(null)} />
      <Modal opened={deleting !== null} onClose={() => setDeleting(null)} title={<Text fw={700}>Удалить профиль?</Text>} centered>
        <Stack gap="md">
          <Text>
            Профиль «{deleting?.name}» и история его изменений будут удалены. Сохранённые подборки и история подборов останутся.
          </Text>
          <ActionError error={remove.error} />
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setDeleting(null)}>
              Отмена
            </Button>
            <Button color="red" leftSection={<IconTrash size={18} />} loading={remove.isPending} onClick={() => void doDelete()}>
              Удалить
            </Button>
          </Group>
        </Stack>
      </Modal>
    </>
  );
}
