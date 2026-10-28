import { Suspense } from 'react';
import { Alert, Button, Card, Group, Progress, Stack, Tabs, Text, ThemeIcon, Tooltip } from '@mantine/core';
import { notifications } from '@mantine/notifications';
import { IconBed, IconBuildingCommunity, IconBuildingMonument, IconRefresh, IconVectorTriangle, IconWorld } from '@tabler/icons-react';
import { errorText } from '../../api/client';
import { useEmbeddingsStatus, useRebuildEmbeddings } from '../../api/queries/kb';
import { PageHeader } from '../../components/PageHeader';
import { LoadingState } from '../../components/states';
import { useAppConfig } from '../../config/ConfigContext';
import { FEATURE_MODULES } from '../../features/registry';
import { AttractionsTab } from './AttractionsTab';
import { CitiesTab } from './CitiesTab';
import { CountriesTab } from './CountriesTab';
import { HotelsTab } from './HotelsTab';
import { Link } from 'react-router';

/** Статус смысловых векторов достопримечательностей и пересчёт через ИИ-сервис. */
function EmbeddingsCard() {
  const status = useEmbeddingsStatus();
  const rebuild = useRebuildEmbeddings();

  const run = async (onlyStale: boolean) => {
    try {
      const r = await rebuild.mutateAsync(onlyStale);
      notifications.show({
        color: r.failed ? 'amber' : 'green',
        title: 'Пересчёт векторов завершён',
        message: `Обработано: ${r.processed}, пропущено: ${r.skipped}, ошибок: ${r.failed}`,
      });
    } catch (e) {
      notifications.show({ color: 'red', title: 'Пересчёт не выполнен', message: errorText(e) });
    }
  };

  const s = status.data;
  const pct = s && s.total > 0 ? Math.round((s.up_to_date / s.total) * 100) : 0;

  return (
    <Card mb="lg">
      <Group justify="space-between" align="flex-start" gap="md" wrap="wrap">
        <Group gap="sm" wrap="nowrap" align="flex-start" style={{ flex: '1 1 380px' }}>
          <ThemeIcon variant="light" color="tour" size={44} radius="md">
            <IconVectorTriangle size={24} />
          </ThemeIcon>
          <Stack gap={6} style={{ flex: 1 }}>
            <Text fw={700}>Смысловые векторы достопримечательностей</Text>
            {status.isPending ? (
              <Text fz="sm" c="dimmed">
                Загрузка статуса…
              </Text>
            ) : status.isError ? (
              <Text fz="sm" c="red">
                {errorText(status.error)}
              </Text>
            ) : s ? (
              <>
                <Progress.Root size="lg" radius="xl" aria-label="Доля актуальных векторов">
                  <Tooltip label={`Актуальны: ${s.up_to_date}`}>
                    <Progress.Section value={s.total ? (s.up_to_date / s.total) * 100 : 0} color="green" />
                  </Tooltip>
                  <Tooltip label={`Устарели: ${s.stale}`}>
                    <Progress.Section value={s.total ? (s.stale / s.total) * 100 : 0} color="amber" />
                  </Tooltip>
                  <Tooltip label={`Отсутствуют: ${s.missing}`}>
                    <Progress.Section value={s.total ? (s.missing / s.total) * 100 : 0} color="red" />
                  </Tooltip>
                </Progress.Root>
                <Text fz="sm">
                  Всего {s.total} · актуальны <b>{s.up_to_date}</b> ({pct} %) · устарели <b>{s.stale}</b> · отсутствуют <b>{s.missing}</b>
                  {s.model ? ` · модель ${s.model}` : ''}
                </Text>
              </>
            ) : null}
          </Stack>
        </Group>
        <Group gap="xs">
          <Button leftSection={<IconRefresh size={18} />} loading={rebuild.isPending} onClick={() => void run(true)}>
            Пересчитать векторы
          </Button>
          <Button variant="subtle" disabled={rebuild.isPending} onClick={() => void run(false)}>
            Пересчитать все
          </Button>
        </Group>
      </Group>
      {s && s.stale + s.missing > 0 && (
        <Alert color="amber" variant="light" mt="md">
          Часть векторов неактуальна — для этих мест соответствие интересам считается менее точно. Нажмите «Пересчитать векторы».
        </Alert>
      )}
    </Card>
  );
}

export function KbPage() {
  const { isEnabled } = useAppConfig();
  // Место для дипломных разделов базы знаний (импорт, OSM, полнота) — подключаются по флагам.
  const enabledModules = FEATURE_MODULES.filter((m) => isEnabled(m.flag));
  const extra = enabledModules.flatMap((m) => (m.nav ?? []).filter((n) => n.placement === 'kb'));
  const extraTabs = enabledModules.flatMap((m) => m.kbTabs ?? []);

  return (
    <>
      <PageHeader
        title="База знаний"
        subtitle="Справочник стран, городов, отелей и достопримечательностей, на котором строится подбор. Объекты не удаляются, а переносятся в архив."
        actions={extra.map((n) => (
          <Button key={n.to} component={Link} to={n.to} variant="light">
            {n.label}
          </Button>
        ))}
      />
      <EmbeddingsCard />
      <Tabs defaultValue="countries" keepMounted={false}>
        <Tabs.List mb="lg">
          <Tabs.Tab value="countries" leftSection={<IconWorld size={18} />}>
            Страны
          </Tabs.Tab>
          <Tabs.Tab value="cities" leftSection={<IconBuildingCommunity size={18} />}>
            Города
          </Tabs.Tab>
          <Tabs.Tab value="hotels" leftSection={<IconBed size={18} />}>
            Отели
          </Tabs.Tab>
          <Tabs.Tab value="attractions" leftSection={<IconBuildingMonument size={18} />}>
            Достопримечательности
          </Tabs.Tab>
          {extraTabs.map((t) => (
            <Tabs.Tab key={t.value} value={t.value} leftSection={<t.icon size={18} />}>
              {t.label}
            </Tabs.Tab>
          ))}
        </Tabs.List>
        <Card>
          <Tabs.Panel value="countries">
            <CountriesTab />
          </Tabs.Panel>
          <Tabs.Panel value="cities">
            <CitiesTab />
          </Tabs.Panel>
          <Tabs.Panel value="hotels">
            <HotelsTab />
          </Tabs.Panel>
          <Tabs.Panel value="attractions">
            <AttractionsTab />
          </Tabs.Panel>
          {extraTabs.map((t) => (
            <Tabs.Panel key={t.value} value={t.value}>
              <Suspense fallback={<LoadingState variant="table" />}>{t.element}</Suspense>
            </Tabs.Panel>
          ))}
        </Card>
      </Tabs>
    </>
  );
}
