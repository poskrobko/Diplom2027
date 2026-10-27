import { Card, Group, SimpleGrid, Stack, Text, Title } from '@mantine/core';
import { IconBuildingCommunity, IconCoin } from '@tabler/icons-react';
import { useParams } from 'react-router';
import { useCountry } from '../../api/queries/catalog';
import { CityCard } from '../../components/CityCard';
import { PageHeader } from '../../components/PageHeader';
import { VisaBadge } from '../../components/badges';
import { EmptyState, ErrorState, LoadingState } from '../../components/states';

export function CountryPage() {
  const id = Number(useParams().id);
  const country = useCountry(id);

  if (country.isPending) return <LoadingState />;
  if (country.isError) return <ErrorState error={country.error} onRetry={() => void country.refetch()} />;
  const c = country.data;

  return (
    <>
      <PageHeader
        crumbs={[{ label: 'Каталог', to: '/catalog' }, { label: c.name }]}
        title={c.name}
        actions={<VisaBadge regime={c.visa_regime} label={c.visa_regime_label} />}
      />
      <Stack gap="xl">
        <Card>
          <Stack gap="sm">
            <Text style={{ whiteSpace: 'pre-line' }}>{c.description || 'Описание страны пока не добавлено.'}</Text>
            <Group gap="lg">
              <Group gap={6}>
                <IconCoin size={18} color="var(--c-ink-muted)" />
                <Text fz="sm">Валюта: {c.currency_code}</Text>
              </Group>
              <Group gap={6}>
                <IconBuildingCommunity size={18} color="var(--c-ink-muted)" />
                <Text fz="sm">Городов в каталоге: {c.cities.length}</Text>
              </Group>
            </Group>
          </Stack>
        </Card>
        <Title order={2}>Города</Title>
        {c.cities.length === 0 ? (
          <EmptyState title="Городов пока нет" description="Эксперт ещё не добавил города этой страны." />
        ) : (
          <SimpleGrid cols={{ base: 1, sm: 2, md: 3 }} spacing="lg">
            {c.cities.map((city) => (
              <CityCard key={city.id} city={{ ...city, country: city.country ?? { id: c.id, name: c.name } }} />
            ))}
          </SimpleGrid>
        )}
      </Stack>
    </>
  );
}
