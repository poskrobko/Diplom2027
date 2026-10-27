import { Button, Center, Group, Stack, Text, Title } from '@mantine/core';
import { IconCompassOff, IconHome, IconMap2 } from '@tabler/icons-react';
import { Link } from 'react-router';

export function NotFoundPage() {
  return (
    <Center py={72}>
      <Stack align="center" gap="md" ta="center" maw={520}>
        <IconCompassOff size={72} stroke={1.3} color="var(--c-primary-strong)" />
        <Text className="score-big" fz={56} c="var(--c-primary-strong)">
          404
        </Text>
        <Title order={1}>Страница не найдена</Title>
        <Text c="dimmed" fz="lg">
          Похоже, этот маршрут не проложен. Проверьте адрес или вернитесь к выбору поездки.
        </Text>
        <Group justify="center">
          <Button component={Link} to="/" leftSection={<IconHome size={18} />}>
            На главную
          </Button>
          <Button component={Link} to="/catalog" variant="light" leftSection={<IconMap2 size={18} />}>
            Открыть каталог
          </Button>
        </Group>
      </Stack>
    </Center>
  );
}
