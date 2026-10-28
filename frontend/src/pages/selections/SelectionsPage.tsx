import { useState } from 'react';
import { Button, Card, Group, Pagination, SimpleGrid, Stack, Text, Title } from '@mantine/core';
import { IconAdjustmentsHorizontal, IconArrowRight, IconBed, IconBookmarks, IconCalendar } from '@tabler/icons-react';
import { Link } from 'react-router';
import { useSelections } from '../../api/queries/selections';
import { PageHeader } from '../../components/PageHeader';
import { EmptyState, ErrorState, LoadingState } from '../../components/states';
import { formatDate, formatNights, monthName } from '../../utils/format';
import { useCompareSelection } from '../../features/selection_compare/useCompareSelection';

export function SelectionsPage() {
  const [page, setPage] = useState(1);
  const selections = useSelections(page);
  // Дипломная редакция (флаг selection_compare): отметки «Сравнить» на карточках и панель сравнения.
  const compare = useCompareSelection();

  return (
    <>
      <PageHeader
        title="Мои подборки"
        subtitle="Сохранённые варианты поездок: город, отель, места для посещения и оценка стоимости."
        actions={
          <Button component={Link} to="/preferences" leftSection={<IconAdjustmentsHorizontal size={18} />}>
            Подобрать поездку
          </Button>
        }
      />
      {selections.isPending ? (
        <LoadingState variant="cards" />
      ) : selections.isError ? (
        <ErrorState error={selections.error} onRetry={() => void selections.refetch()} />
      ) : selections.data.items.length === 0 ? (
        <EmptyState
          icon={<IconBookmarks size={34} />}
          title="Подборок пока нет"
          description="Выполните подбор, откройте понравившийся город, выберите отель и места — и сохраните подборку."
          action={
            <Button component={Link} to="/preferences">
              Подобрать поездку
            </Button>
          }
        />
      ) : (
        <Stack gap="lg">
          {compare.hint}
          <SimpleGrid cols={{ base: 1, sm: 2, lg: 3 }} spacing="lg">
            {selections.data.items.map((s) => compare.wrap(s.id,
              <Card key={s.id} component={Link} to={`/selections/${s.id}`} style={{ textDecoration: 'none', color: 'inherit' }}>
                <Stack gap="sm">
                  <Text fz="xs" fw={700} tt="uppercase" c="var(--c-primary-strong)" style={{ letterSpacing: '.06em' }}>
                    {s.city.name}
                    {'country' in s.city && s.city.country ? `, ${s.city.country.name}` : ''}
                  </Text>
                  <Title order={3} lineClamp={2}>
                    {s.title}
                  </Title>
                  <Group gap={6}>
                    <IconCalendar size={16} color="var(--c-ink-muted)" />
                    <Text fz="sm">
                      {monthName(s.month, 'nominative', true)}, {formatNights(s.nights)}
                    </Text>
                  </Group>
                  <Group gap={6} wrap="nowrap">
                    <IconBed size={16} color="var(--c-ink-muted)" />
                    <Text fz="sm" lineClamp={1}>
                      {s.hotel_name ?? 'Отель не выбран'}
                    </Text>
                  </Group>
                  <Group justify="space-between" mt="xs">
                    <Text fz="xs" c="dimmed">
                      Сохранено {formatDate(s.created_at)}
                    </Text>
                    <IconArrowRight size={18} color="var(--c-primary-strong)" />
                  </Group>
                </Stack>
              </Card>,
            ))}
          </SimpleGrid>
          {selections.data.total > selections.data.page_size && (
            <Group justify="center">
              <Pagination total={Math.ceil(selections.data.total / selections.data.page_size)} value={page} onChange={setPage} />
            </Group>
          )}
        </Stack>
      )}
      {compare.bar}
    </>
  );
}
