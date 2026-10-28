import { useState } from 'react';
import { Card, CloseButton, Group, Pagination, SimpleGrid, Stack, Text, TextInput, Title } from '@mantine/core';
import { useDebouncedValue } from '@mantine/hooks';
import { IconArrowRight, IconBuildingCommunity, IconSearch, IconWorld } from '@tabler/icons-react';
import { Link } from 'react-router';
import { useCatalogCities, useCountries } from '../../api/queries/catalog';
import { CityCard } from '../../components/CityCard';
import { PageHeader } from '../../components/PageHeader';
import { VisaBadge } from '../../components/badges';
import { EmptyState, ErrorState, LoadingState } from '../../components/states';
import { plural } from '../../utils/format';
import { CatalogMapSlot } from '../../features/slots';

const PAGE_SIZE = 12;

function CitySearchResults({ search }: { search: string }) {
  const [page, setPage] = useState(1);
  const cities = useCatalogCities({ search, page, page_size: PAGE_SIZE });
  if (cities.isPending) return <LoadingState variant="cards" count={3} />;
  if (cities.isError) return <ErrorState error={cities.error} onRetry={() => void cities.refetch()} />;
  const { items, total } = cities.data;
  if (items.length === 0) {
    return <EmptyState title="Ничего не найдено" description={`По запросу «${search}» городов нет. Попробуйте другое название.`} />;
  }
  const pages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  return (
    <Stack gap="md">
      <Text c="dimmed">
        Найдено: {total} {plural(total, ['город', 'города', 'городов'])}
      </Text>
      <SimpleGrid cols={{ base: 1, sm: 2, md: 3 }} spacing="lg">
        {items.map((c) => (
          <CityCard key={c.id} city={c} />
        ))}
      </SimpleGrid>
      {pages > 1 && <Pagination total={pages} value={page} onChange={setPage} />}
    </Stack>
  );
}

export function CatalogPage() {
  const [search, setSearch] = useState('');
  const [debounced] = useDebouncedValue(search.trim(), 350);
  const countries = useCountries();

  return (
    <>
      <PageHeader
        title="Каталог направлений"
        subtitle="Страны и города, из которых система подбирает поездку. Визовый режим указан для граждан Республики Беларусь."
      />
      <Stack gap="xl">
        <TextInput
          size="md"
          maw={560}
          placeholder="Поиск города, например «Анталья»"
          aria-label="Поиск по городам"
          leftSection={<IconSearch size={18} />}
          value={search}
          onChange={(e) => setSearch(e.currentTarget.value)}
          rightSection={search ? <CloseButton aria-label="Очистить" onClick={() => setSearch('')} /> : null}
        />

        {debounced.length >= 2 ? (
          <CitySearchResults key={debounced} search={debounced} />
        ) : countries.isPending ? (
          <LoadingState variant="cards" />
        ) : countries.isError ? (
          <ErrorState error={countries.error} onRetry={() => void countries.refetch()} />
        ) : countries.data.length === 0 ? (
          <EmptyState title="Стран пока нет" description="База знаний ещё не заполнена." icon={<IconWorld size={34} />} />
        ) : (
          <SimpleGrid cols={{ base: 1, sm: 2, md: 3 }} spacing="lg">
            {countries.data.map((country) => (
              <Card
                key={country.id}
                component={Link}
                to={`/catalog/countries/${country.id}`}
                style={{ textDecoration: 'none', color: 'inherit' }}
              >
                <Stack gap="sm">
                  <Group justify="space-between" wrap="nowrap" align="flex-start">
                    <Title order={3}>{country.name}</Title>
                    <Text fz="sm" fw={700} c="dimmed">
                      {country.iso_code}
                    </Text>
                  </Group>
                  <VisaBadge regime={country.visa_regime} label={country.visa_regime_label} />
                  <Group justify="space-between">
                    <Group gap={6}>
                      <IconBuildingCommunity size={18} color="var(--c-ink-muted)" />
                      <Text fz="sm">
                        {country.cities_count} {plural(country.cities_count, ['город', 'города', 'городов'])}
                      </Text>
                    </Group>
                    <IconArrowRight size={18} color="var(--c-primary-strong)" />
                  </Group>
                </Stack>
              </Card>
            ))}
          </SimpleGrid>
        )}
        {debounced.length < 2 && <CatalogMapSlot />}
      </Stack>
    </>
  );
}
