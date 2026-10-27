import { Box, Button, Card, Group, SimpleGrid, Stack, Text, ThemeIcon, Title } from '@mantine/core';
import {
  IconAdjustmentsHorizontal,
  IconArrowRight,
  IconBookmarks,
  IconChartBar,
  IconMap2,
  IconShieldCheck,
  IconSparkles,
} from '@tabler/icons-react';
import { Link } from 'react-router';
import { useCatalogCities } from '../api/queries/catalog';
import { useAuth } from '../auth/AuthContext';
import { CityCard } from '../components/CityCard';
import { EmptyState, ErrorState, LoadingState } from '../components/states';

const STEPS = [
  {
    icon: IconAdjustmentsHorizontal,
    title: 'Расскажите о поездке',
    text: 'Опишите отпуск своими словами или заполните анкету: месяц, бюджет, состав группы и что для вас важно.',
  },
  {
    icon: IconChartBar,
    title: 'Получите рейтинг направлений',
    text: 'Система отсеет неподходящие города и упорядочит остальные методом TOPSIS — с объяснением каждого балла.',
  },
  {
    icon: IconBookmarks,
    title: 'Соберите подборку',
    text: 'Выберите отель и достопримечательности в понравившемся городе и сохраните подборку, чтобы вернуться к ней.',
  },
];

export function HomePage() {
  const { user } = useAuth();
  const cities = useCatalogCities({ page: 1, page_size: 6 });

  return (
    <Stack gap={48}>
      <Box className="hero" px={{ base: 'lg', sm: 48 }} py={{ base: 40, sm: 64 }}>
        <Stack gap="lg" maw={640} pos="relative" style={{ zIndex: 1 }}>
          <Group gap={8}>
            <ThemeIcon variant="light" color="tour" radius="xl" size={28}>
              <IconSparkles size={16} />
            </ThemeIcon>
            <Text fw={700} c="var(--c-primary-strong)">
              Поддержка выбора туристического продукта
            </Text>
          </Group>
          <Title order={1} fz={{ base: 30, sm: 44 }} lh={1.15}>
            Поездка, которая подходит именно вам
          </Title>
          <Text fz={{ base: 'md', sm: 'lg' }} c="var(--c-ink)">
            ТурПодбор сравнивает направления по стоимости, климату, пляжам, культуре, безопасности и вашим интересам,
            а затем помогает выбрать отель и места для посещения. Без бронирования и навязчивых предложений — только
            взвешенное решение.
          </Text>
          <Group gap="sm">
            <Button size="lg" component={Link} to={user ? '/preferences' : '/register'} rightSection={<IconArrowRight size={20} />}>
              Подобрать поездку
            </Button>
            <Button size="lg" variant="outline" component={Link} to="/catalog" leftSection={<IconMap2 size={20} />}>
              Смотреть каталог
            </Button>
          </Group>
        </Stack>
        <div className="hero-wave" />
      </Box>

      <Stack gap="lg">
        <Title order={2}>Как работает подбор</Title>
        <SimpleGrid cols={{ base: 1, md: 3 }} spacing="lg">
          {STEPS.map((step, i) => (
            <Card key={step.title}>
              <Group gap="md" mb="sm" wrap="nowrap">
                <span className="step-number">{i + 1}</span>
                <step.icon size={28} stroke={1.6} color="var(--c-primary-strong)" />
              </Group>
              <Title order={3} mb={6}>
                {step.title}
              </Title>
              <Text c="dimmed">{step.text}</Text>
            </Card>
          ))}
        </SimpleGrid>
        <Group gap={8} c="dimmed">
          <IconShieldCheck size={18} />
          <Text fz="sm" c="dimmed">
            Ваши предпочтения хранятся в зашифрованном виде и используются только для подбора.
          </Text>
        </Group>
      </Stack>

      <Stack gap="lg">
        <Group justify="space-between" align="flex-end">
          <Title order={2}>Популярные направления</Title>
          <Button component={Link} to="/catalog" variant="subtle" rightSection={<IconArrowRight size={18} />}>
            Весь каталог
          </Button>
        </Group>
        {cities.isPending ? (
          <LoadingState variant="cards" count={6} />
        ) : cities.isError ? (
          <ErrorState error={cities.error} onRetry={() => void cities.refetch()} />
        ) : cities.data.items.length === 0 ? (
          <EmptyState title="Каталог пока пуст" description="Эксперт ещё не добавил направления. Загляните позже." />
        ) : (
          <SimpleGrid cols={{ base: 1, sm: 2, md: 3 }} spacing="lg">
            {cities.data.items.slice(0, 6).map((city) => (
              <CityCard key={city.id} city={city} />
            ))}
          </SimpleGrid>
        )}
      </Stack>
    </Stack>
  );
}
