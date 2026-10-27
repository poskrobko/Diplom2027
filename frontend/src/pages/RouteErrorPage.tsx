import { Button, Center, Container, Stack, Text, Title } from '@mantine/core';
import { IconAlertTriangle, IconRefresh } from '@tabler/icons-react';
import { isRouteErrorResponse, useRouteError } from 'react-router';
import { NotFoundPage } from './NotFoundPage';

/** Непредвиденная ошибка отрисовки — вместо белого экрана. */
export function RouteErrorPage() {
  const error = useRouteError();
  if (isRouteErrorResponse(error) && error.status === 404) {
    return (
      <Container size="md">
        <NotFoundPage />
      </Container>
    );
  }
  return (
    <Center py={96} px="md">
      <Stack align="center" ta="center" maw={520} gap="md">
        <IconAlertTriangle size={64} color="var(--c-danger)" />
        <Title order={1}>Что-то пошло не так</Title>
        <Text c="dimmed">Произошла непредвиденная ошибка интерфейса. Обновите страницу — данные на сервере не пострадали.</Text>
        <Button leftSection={<IconRefresh size={18} />} onClick={() => window.location.reload()}>
          Обновить страницу
        </Button>
      </Stack>
    </Center>
  );
}
