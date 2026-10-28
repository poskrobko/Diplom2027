import { Badge, Button, Card, Grid, Group, Modal, SimpleGrid, Stack, Text, ThemeIcon, Title } from '@mantine/core';
import { useDisclosure } from '@mantine/hooks';
import { notifications } from '@mantine/notifications';
import {
  IconBulb,
  IconBuildingMonument,
  IconCalendar,
  IconChartBar,
  IconMapPin,
  IconPrinter,
  IconTrash,
  IconUsers,
} from '@tabler/icons-react';
import { Link, useNavigate, useParams } from 'react-router';
import { useDeleteSelection, useSelection } from '../../api/queries/selections';
import { AttractionCard } from '../../components/AttractionCard';
import { CostBlock } from '../../components/CostBlock';
import { HotelCard } from '../../components/HotelCard';
import { PageHeader } from '../../components/PageHeader';
import { ScoreValue } from '../../components/badges';
import { ActionError, EmptyState, ErrorState, LoadingState } from '../../components/states';
import { formatDateTime, formatNights, formatPeople, monthName, scoreToPercent } from '../../utils/format';
import { SelectionExtrasSlot } from '../../features/slots';

export function SelectionPage() {
  const id = Number(useParams().id);
  const navigate = useNavigate();
  const selection = useSelection(id);
  const remove = useDeleteSelection();
  const [confirmOpen, confirm] = useDisclosure(false);

  if (selection.isPending) return <LoadingState />;
  if (selection.isError) return <ErrorState error={selection.error} onRetry={() => void selection.refetch()} />;
  const s = selection.data;
  const attractions = [...s.attractions].sort((a, b) => a.position - b.position);

  const doDelete = async () => {
    try {
      await remove.mutateAsync(s.id);
      notifications.show({ color: 'green', title: 'Подборка удалена', message: s.title });
      navigate('/selections', { replace: true });
    } catch {
      /* ошибка показывается в окне */
    }
  };

  return (
    <>
      <PageHeader
        crumbs={[{ label: 'Мои подборки', to: '/selections' }, { label: s.title }]}
        title={s.title}
        subtitle={`${s.city.name}, ${s.city.country.name} · сохранено ${formatDateTime(s.created_at)}`}
        actions={
          <>
            <Button variant="default" leftSection={<IconPrinter size={18} />} onClick={() => window.print()} className="no-print">
              Печать
            </Button>
            <Button component={Link} to={`/results/${s.run_id}`} variant="light" leftSection={<IconChartBar size={18} />} className="no-print">
              Результаты подбора
            </Button>
            <Button color="red" variant="outline" leftSection={<IconTrash size={18} />} onClick={confirm.open} className="no-print">
              Удалить
            </Button>
          </>
        }
      />

      <Stack gap="xl">
        <SimpleGrid cols={{ base: 1, xs: 2, md: 4 }} spacing="md">
          <Card withBorder shadow="none" padding="md">
            <Group gap="sm" wrap="nowrap">
              <ThemeIcon variant="light" color="tour" size={40} radius="md">
                <IconMapPin size={22} />
              </ThemeIcon>
              <Stack gap={0}>
                <Text fz="xs" c="dimmed" fw={600}>
                  Направление
                </Text>
                <Text fw={700} component={Link} to={`/catalog/cities/${s.city.id}`} c="var(--c-primary-strong)">
                  {s.city.name}
                </Text>
              </Stack>
            </Group>
          </Card>
          <Card withBorder shadow="none" padding="md">
            <Group gap="sm" wrap="nowrap">
              <ThemeIcon variant="light" color="tour" size={40} radius="md">
                <IconCalendar size={22} />
              </ThemeIcon>
              <Stack gap={0}>
                <Text fz="xs" c="dimmed" fw={600}>
                  Период
                </Text>
                <Text fw={700}>
                  {monthName(s.month, 'nominative', true)}, {formatNights(s.nights)}
                </Text>
              </Stack>
            </Group>
          </Card>
          <Card withBorder shadow="none" padding="md">
            <Group gap="sm" wrap="nowrap">
              <ThemeIcon variant="light" color="tour" size={40} radius="md">
                <IconUsers size={22} />
              </ThemeIcon>
              <Stack gap={0}>
                <Text fz="xs" c="dimmed" fw={600}>
                  Путешественников
                </Text>
                <Text fw={700}>{formatPeople(s.travelers)}</Text>
              </Stack>
            </Group>
          </Card>
          <Card withBorder shadow="none" padding="md">
            <Stack gap={2}>
              <Text fz="xs" c="dimmed" fw={600}>
                Соответствие города
              </Text>
              {s.city_score !== null ? <ScoreValue score={s.city_score} size="sm" /> : <Text fw={700}>—</Text>}
            </Stack>
          </Card>
        </SimpleGrid>

        {s.explanation && (
          <Card style={{ background: 'linear-gradient(135deg, #FFF8E1 0%, #FFFBF2 70%)' }}>
            <Group gap="sm" mb="xs" wrap="nowrap">
              <ThemeIcon color="amber" variant="filled" radius="xl" size={36}>
                <IconBulb size={20} />
              </ThemeIcon>
              <Title order={2} fz={22}>
                Почему мы это советуем
              </Title>
            </Group>
            <Text style={{ whiteSpace: 'pre-line' }}>{s.explanation}</Text>
          </Card>
        )}

        <Grid gap="lg">
          <Grid.Col span={{ base: 12, md: 8 }}>
            <Stack gap="md">
              <Title order={2}>Отель</Title>
              {s.hotel ? (
                <HotelCard
                  hotel={s.hotel}
                  extra={
                    s.hotel_score !== null ? (
                      <Badge variant="light" color="amber" size="lg" tt="none">
                        {scoreToPercent(s.hotel_score)} / 100
                      </Badge>
                    ) : undefined
                  }
                />
              ) : (
                <EmptyState title="Отель не выбран" description="В подборку не включён отель." />
              )}
            </Stack>
          </Grid.Col>
          <Grid.Col span={{ base: 12, md: 4 }}>
            <Stack gap="md">
              <Title order={2}>Стоимость</Title>
              <CostBlock cost={s.estimated_cost} title="Оценка на группу" />
            </Stack>
          </Grid.Col>
        </Grid>

        <Stack gap="md">
          <Group gap="sm">
            <IconBuildingMonument size={24} color="var(--c-primary-strong)" />
            <Title order={2}>Что посмотреть ({attractions.length})</Title>
          </Group>
          {attractions.length === 0 ? (
            <EmptyState title="Места не выбраны" description="В подборку не включены достопримечательности." />
          ) : (
            <SimpleGrid cols={{ base: 1, sm: 2, lg: 3 }} spacing="lg">
              {attractions.map((a, i) => (
                <AttractionCard
                  key={a.attraction.id}
                  attraction={a.attraction}
                  extra={
                    <span className="rank-circle" style={{ minWidth: 34, height: 34, fontSize: 14 }}>
                      {i + 1}
                    </span>
                  }
                />
              ))}
            </SimpleGrid>
          )}
        </Stack>

        <SelectionExtrasSlot selection={s} />
      </Stack>

      <Modal opened={confirmOpen} onClose={confirm.close} title={<Text fw={700}>Удалить подборку?</Text>} centered>
        <Stack gap="md">
          <Text>Подборка «{s.title}» будет удалена без возможности восстановления. Результаты подбора сохранятся в истории.</Text>
          <ActionError error={remove.error} />
          <Group justify="flex-end">
            <Button variant="default" onClick={confirm.close}>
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
