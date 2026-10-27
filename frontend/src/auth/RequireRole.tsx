import type { ReactNode } from 'react';
import { Navigate, useLocation } from 'react-router';
import { Button, Center, Loader, Stack, Text, Title } from '@mantine/core';
import { IconLock } from '@tabler/icons-react';
import { Link } from 'react-router';
import type { Role } from '../api/types';
import { useAuth } from './AuthContext';
import { ROLE_LABELS } from './roles';

/** Защита маршрута: гостя отправляет на вход, при недостатке прав показывает сообщение. */
export function RequireRole({ role, children }: { role: Role; children: ReactNode }) {
  const { user, initializing, hasRole } = useAuth();
  const location = useLocation();

  if (initializing) {
    return (
      <Center py={80}>
        <Loader color="tour" />
      </Center>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace state={{ from: location.pathname + location.search }} />;
  }
  if (!hasRole(role)) {
    return (
      <Center py={64}>
        <Stack align="center" gap="sm" maw={480} ta="center">
          <IconLock size={48} stroke={1.5} color="var(--c-ink-muted)" />
          <Title order={2}>Недостаточно прав</Title>
          <Text c="dimmed">
            Этот раздел доступен роли «{ROLE_LABELS[role]}» и выше. Ваша роль — «{ROLE_LABELS[user.role]}».
          </Text>
          <Button component={Link} to="/" variant="light">
            На главную
          </Button>
        </Stack>
      </Center>
    );
  }
  return <>{children}</>;
}

/** Страницы только для гостя (вход, регистрация): вошедшего пользователя отправляет дальше. */
export function GuestOnly({ children }: { children: ReactNode }) {
  const { user, initializing } = useAuth();
  const location = useLocation();
  if (initializing) return null;
  if (user) {
    const from = (location.state as { from?: string } | null)?.from;
    return <Navigate to={from && from !== '/login' ? from : '/'} replace />;
  }
  return <>{children}</>;
}
