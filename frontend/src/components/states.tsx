import type { ReactNode } from 'react';
import { Alert, Button, Card, Group, SimpleGrid, Skeleton, Stack, Text, ThemeIcon, Title } from '@mantine/core';
import { IconAlertTriangle, IconMoodEmpty, IconRefresh } from '@tabler/icons-react';
import { ApiError, errorText } from '../api/client';

/** Скелетоны на время загрузки: «cards» — сетка карточек, «table» — строки, «page» — заголовок и блоки. */
export function LoadingState({ variant = 'page', count = 6 }: { variant?: 'cards' | 'table' | 'page'; count?: number }) {
  if (variant === 'cards') {
    return (
      <SimpleGrid cols={{ base: 1, sm: 2, md: 3 }} spacing="lg" aria-busy="true" aria-label="Загрузка">
        {Array.from({ length: count }, (_, i) => (
          <Card key={i}>
            <Skeleton height={20} width="60%" mb="sm" />
            <Skeleton height={12} mb={8} />
            <Skeleton height={12} width="80%" mb="md" />
            <Skeleton height={28} width={120} radius="xl" />
          </Card>
        ))}
      </SimpleGrid>
    );
  }
  if (variant === 'table') {
    return (
      <Stack gap="xs" aria-busy="true" aria-label="Загрузка">
        <Skeleton height={36} />
        {Array.from({ length: count }, (_, i) => (
          <Skeleton key={i} height={28} />
        ))}
      </Stack>
    );
  }
  return (
    <Stack gap="lg" aria-busy="true" aria-label="Загрузка">
      <Skeleton height={32} width="45%" />
      <Skeleton height={16} width="70%" />
      <SimpleGrid cols={{ base: 1, md: 2 }} spacing="lg">
        <Skeleton height={180} radius="lg" />
        <Skeleton height={180} radius="lg" />
      </SimpleGrid>
      <Skeleton height={240} radius="lg" />
    </Stack>
  );
}

/** Ошибка загрузки: текст из detail + «Повторить». */
export function ErrorState({ error, onRetry, title = 'Не удалось загрузить данные' }: { error: unknown; onRetry?: () => void; title?: string }) {
  const notFound = error instanceof ApiError && error.status === 404;
  return (
    <Card withBorder shadow="none" py="xl">
      <Stack align="center" gap="sm" ta="center">
        <ThemeIcon size={56} radius="xl" color="red" variant="light">
          <IconAlertTriangle size={30} />
        </ThemeIcon>
        <Title order={3}>{notFound ? 'Не найдено' : title}</Title>
        <Text c="dimmed" maw={520}>
          {errorText(error)}
        </Text>
        {onRetry && !notFound && (
          <Button leftSection={<IconRefresh size={18} />} variant="light" onClick={onRetry}>
            Повторить
          </Button>
        )}
      </Stack>
    </Card>
  );
}

/** Пустое состояние: понятный текст и действие. */
export function EmptyState({
  title,
  description,
  action,
  icon,
}: {
  title: string;
  description?: ReactNode;
  action?: ReactNode;
  icon?: ReactNode;
}) {
  return (
    <Card withBorder shadow="none" py={40}>
      <Stack align="center" gap="sm" ta="center">
        <ThemeIcon size={64} radius="xl" color="amber" variant="light">
          {icon ?? <IconMoodEmpty size={34} />}
        </ThemeIcon>
        <Title order={3}>{title}</Title>
        {description && (
          <Text c="dimmed" maw={520}>
            {description}
          </Text>
        )}
        {action && <Group justify="center">{action}</Group>}
      </Stack>
    </Card>
  );
}

/** Ошибка действия (сохранение, отправка формы). */
export function ActionError({ error }: { error: unknown }) {
  if (!error) return null;
  return (
    <Alert color="red" variant="light" icon={<IconAlertTriangle size={20} />} title="Не удалось выполнить действие">
      {errorText(error)}
    </Alert>
  );
}
