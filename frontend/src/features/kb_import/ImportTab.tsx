import { useState } from 'react';
import {
  Accordion,
  Alert,
  Badge,
  Box,
  Button,
  Card,
  FileInput,
  Group,
  SegmentedControl,
  SimpleGrid,
  Stack,
  Table,
  Text,
  Title,
} from '@mantine/core';
import { notifications } from '@mantine/notifications';
import {
  IconAlertTriangle,
  IconCircleCheck,
  IconDatabaseImport,
  IconDownload,
  IconFileSpreadsheet,
  IconHelpCircle,
  IconHistory,
  IconUpload,
} from '@tabler/icons-react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, apiDownload, errorText } from '../../api/client';
import { asList } from '../../api/queries/common';
import type { ImportEntity, ImportJob, ImportJobShort, Page } from '../../api/types';
import { ActionError, EmptyState, ErrorState, LoadingState } from '../../components/states';
import { formatDateTime } from '../../utils/format';

const ENTITIES: { value: ImportEntity; label: string; hint: string }[] = [
  { value: 'cities', label: 'Города', hint: 'Ключ — страна (ISO-код) и название города; оценки эксперта — в столбцах критериев.' },
  { value: 'hotels', label: 'Отели', hint: 'Ключ — город и название отеля; удобства перечисляются кодами через «|».' },
  { value: 'attractions', label: 'Достопримечательности', hint: 'Ключ — город и название; категория — код (museum, history …); часы работы — в формате OpenStreetMap.' },
  { value: 'climate', label: 'Климат', hint: 'Ключ — город и месяц (1–12): температура воздуха, осадки, температура моря.' },
];

const STATUS: Record<string, { label: string; color: string }> = {
  validated: { label: 'Проверен', color: 'amber' },
  imported: { label: 'Импортирован', color: 'green' },
  failed: { label: 'Ошибки', color: 'red' },
};
const ENTITY_LABEL = Object.fromEntries(ENTITIES.map((e) => [e.value, e.label]));

function Stat({ label, value, color }: { label: string; value: number; color?: string }) {
  return (
    <Card withBorder shadow="none" padding="sm">
      <Text fz="xs" c="dimmed" fw={600}>
        {label}
      </Text>
      <Text fz={26} fw={800} ff="var(--font-heading)" c={color}>
        {value}
      </Text>
    </Card>
  );
}

function JobResult({ job, onCommit, committing }: { job: ImportJob; onCommit: () => void; committing: boolean }) {
  const st = STATUS[job.status] ?? { label: job.status, color: 'ink' };
  const errors = [...job.errors].sort((a, b) => a.row - b.row);
  return (
    <Card withBorder shadow="none">
      <Stack gap="md">
        <Group justify="space-between">
          <Title order={3}>{job.status === 'imported' ? 'Результат импорта' : 'Результат проверки'}</Title>
          <Badge color={st.color} variant="light" size="lg" tt="none">
            {st.label}
          </Badge>
        </Group>
        <SimpleGrid cols={{ base: 2, sm: 4 }} spacing="sm">
          <Stat label="Строк в файле" value={job.total} />
          <Stat label={job.status === 'imported' ? 'Создано' : 'Будет создано'} value={job.created} color="var(--c-success)" />
          <Stat label={job.status === 'imported' ? 'Обновлено' : 'Будет обновлено'} value={job.updated} color="var(--c-primary-strong)" />
          <Stat label="Пропущено" value={job.skipped} color={job.skipped ? 'var(--c-danger)' : undefined} />
        </SimpleGrid>
        {errors.length > 0 ? (
          <Stack gap="xs">
            <Group gap="sm">
              <IconAlertTriangle size={20} color="var(--c-danger)" />
              <Text fw={700}>Ошибки в файле: {errors.length}</Text>
            </Group>
            <Box className="table-scroll" mah={320} style={{ overflowY: 'auto' }}>
              <Table striped verticalSpacing={6} miw={520} aria-label="Ошибки импорта">
                <Table.Thead>
                  <Table.Tr>
                    <Table.Th w={80}>Строка</Table.Th>
                    <Table.Th w={160}>Поле</Table.Th>
                    <Table.Th>Что не так</Table.Th>
                  </Table.Tr>
                </Table.Thead>
                <Table.Tbody>
                  {errors.map((e, i) => (
                    <Table.Tr key={`${e.row}-${e.field}-${i}`}>
                      <Table.Td fw={700}>{e.row}</Table.Td>
                      <Table.Td>
                        <Text fz="sm" ff="monospace">
                          {e.field ?? '—'}
                        </Text>
                      </Table.Td>
                      <Table.Td fz="sm">{e.message}</Table.Td>
                    </Table.Tr>
                  ))}
                </Table.Tbody>
              </Table>
            </Box>
          </Stack>
        ) : (
          job.status !== 'failed' && (
            <Alert color="green" variant="light" icon={<IconCircleCheck size={18} />}>
              Ошибок не найдено.
            </Alert>
          )
        )}
        {job.status === 'validated' && (
          <Stack gap="xs">
            {errors.length > 0 && (
              <Text fz="sm" c="dimmed">
                Строки с ошибками будут пропущены; остальные — записаны в базу знаний.
              </Text>
            )}
            <Group>
              <Button leftSection={<IconDatabaseImport size={18} />} onClick={onCommit} loading={committing} disabled={job.created + job.updated === 0}>
                Импортировать
              </Button>
            </Group>
          </Stack>
        )}
      </Stack>
    </Card>
  );
}

function JobsHistory() {
  const jobs = useQuery({
    queryKey: ['kb', 'import', 'jobs'],
    queryFn: async () => asList(await api.get<ImportJobShort[] | Page<ImportJobShort>>('/kb/import/jobs')),
  });
  if (jobs.isPending) return <LoadingState variant="table" count={3} />;
  if (jobs.isError) return <ErrorState error={jobs.error} onRetry={() => void jobs.refetch()} />;
  if (jobs.data.length === 0) return <EmptyState title="Импортов ещё не было" description="Здесь появятся проверенные и загруженные файлы." />;
  return (
    <Box className="table-scroll">
      <Table striped verticalSpacing="sm" miw={760}>
        <Table.Thead>
          <Table.Tr>
            <Table.Th>Дата</Table.Th>
            <Table.Th>Справочник</Table.Th>
            <Table.Th>Файл</Table.Th>
            <Table.Th>Статус</Table.Th>
            <Table.Th ta="right">Строк</Table.Th>
            <Table.Th ta="right">Создано</Table.Th>
            <Table.Th ta="right">Обновлено</Table.Th>
            <Table.Th ta="right">Пропущено</Table.Th>
          </Table.Tr>
        </Table.Thead>
        <Table.Tbody>
          {jobs.data.map((j) => {
            const st = STATUS[j.status] ?? { label: j.status, color: 'ink' };
            return (
              <Table.Tr key={j.id ?? j.job_id}>
                <Table.Td>{formatDateTime(j.committed_at ?? j.created_at)}</Table.Td>
                <Table.Td>{ENTITY_LABEL[j.entity] ?? j.entity}</Table.Td>
                <Table.Td>
                  <Text fz="sm" lineClamp={1} maw={220}>
                    {j.file_name ?? '—'}
                  </Text>
                </Table.Td>
                <Table.Td>
                  <Badge color={st.color} variant="light" tt="none">
                    {st.label}
                  </Badge>
                </Table.Td>
                <Table.Td ta="right">{j.total}</Table.Td>
                <Table.Td ta="right">{j.created}</Table.Td>
                <Table.Td ta="right">{j.updated}</Table.Td>
                <Table.Td ta="right">{j.skipped}</Table.Td>
              </Table.Tr>
            );
          })}
        </Table.Tbody>
      </Table>
    </Box>
  );
}

/** Вкладка «Импорт» базы знаний (флаг kb_import): проверка файла → предпросмотр ошибок → запись. */
export function ImportTab() {
  const qc = useQueryClient();
  const [entity, setEntity] = useState<ImportEntity>('attractions');
  const [file, setFile] = useState<File | null>(null);
  const [job, setJob] = useState<ImportJob | null>(null);
  const [downloading, setDownloading] = useState(false);

  const validate = useMutation({
    mutationFn: ({ f, e }: { f: File; e: ImportEntity }) => {
      const fd = new FormData();
      fd.append('file', f, f.name);
      return api.upload<ImportJob>('/kb/import', fd, { entity: e, dry_run: true });
    },
    onSuccess: (j) => {
      setJob({ ...j, errors: j.errors ?? [] });
      void qc.invalidateQueries({ queryKey: ['kb', 'import', 'jobs'] });
    },
  });
  const commit = useMutation({
    mutationFn: (id: number) => api.post<ImportJob>(`/kb/import/${id}/commit`),
    onSuccess: (j) => {
      setJob({ ...j, errors: j.errors ?? [] });
      void qc.invalidateQueries({ queryKey: ['kb'] });
      void qc.invalidateQueries({ queryKey: ['catalog'] });
      notifications.show({ color: 'green', title: 'Импорт выполнен', message: `Создано: ${j.created}, обновлено: ${j.updated}, пропущено: ${j.skipped}` });
    },
  });

  const download = async () => {
    setDownloading(true);
    try {
      await apiDownload('/kb/import/template', { entity, format: 'csv' }, `tourpodbor-${entity}-template.csv`);
    } catch (e) {
      notifications.show({ color: 'red', title: 'Шаблон не загружен', message: errorText(e) });
    } finally {
      setDownloading(false);
    }
  };

  const info = ENTITIES.find((e) => e.value === entity);

  return (
    <Stack gap="lg">
      <Stack gap="md">
        <Group gap="sm">
          <IconFileSpreadsheet size={22} color="var(--c-primary-strong)" />
          <Title order={3}>Загрузка справочника из файла</Title>
        </Group>
        <Text fz="sm" c="dimmed">
          Файл сначала проверяется — в базу ничего не записывается, пока вы не нажмёте «Импортировать». Существующие объекты
          обновляются, новые — создаются.
        </Text>
        <Stack gap={6}>
          <Text fw={600} fz="sm">
            Что загружаем
          </Text>
          <SegmentedControl
            color="tour"
            value={entity}
            onChange={(v) => {
              setEntity(v as ImportEntity);
              setJob(null);
              validate.reset();
            }}
            data={ENTITIES.map((e) => ({ value: e.value, label: e.label }))}
            fullWidth
          />
          {info && (
            <Text fz="xs" c="dimmed">
              {info.hint}
            </Text>
          )}
        </Stack>
        <Group align="flex-end" gap="sm" wrap="wrap">
          <FileInput
            label="Файл CSV или JSON"
            description="CSV в кодировке UTF-8, разделитель «;» или «,»; JSON — в формате файлов seed"
            placeholder="Выберите файл"
            accept=".csv,.json,text/csv,application/json"
            value={file}
            onChange={(f) => {
              setFile(f);
              setJob(null);
              validate.reset();
            }}
            clearable
            leftSection={<IconUpload size={16} />}
            style={{ flex: '1 1 320px' }}
          />
          <Button variant="default" leftSection={<IconDownload size={18} />} onClick={() => void download()} loading={downloading}>
            Скачать шаблон
          </Button>
          <Button leftSection={<IconCircleCheck size={18} />} disabled={!file} loading={validate.isPending} onClick={() => file && validate.mutate({ f: file, e: entity })}>
            Проверить файл
          </Button>
        </Group>
        <ActionError error={validate.error ?? commit.error} />
      </Stack>
      {job && <JobResult job={job} committing={commit.isPending} onCommit={() => commit.mutate(job.job_id)} />}
      <Accordion variant="contained" radius="lg">
        <Accordion.Item value="help">
          <Accordion.Control icon={<IconHelpCircle size={20} color="var(--c-primary-strong)" />}>
            <Text fw={700}>Как подготовить файл</Text>
          </Accordion.Control>
          <Accordion.Panel>
            <Text fz="sm">
              Скачайте шаблон — в нём уже есть все нужные столбцы и пример строки. Заполните его в Excel или LibreOffice и
              сохраните как «CSV UTF-8». Номера строк в списке ошибок соответствуют строкам файла (заголовок — строка 1).
            </Text>
          </Accordion.Panel>
        </Accordion.Item>
      </Accordion>
      <Stack gap="sm">
        <Group gap="sm">
          <IconHistory size={20} color="var(--c-primary-strong)" />
          <Title order={3}>История загрузок</Title>
        </Group>
        <JobsHistory />
      </Stack>
    </Stack>
  );
}
