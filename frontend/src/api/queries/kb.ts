import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../client';
import type {
  Attraction,
  AttractionInput,
  CityDetail,
  CityInput,
  CityShort,
  ClimateMonth,
  Country,
  CountryInput,
  CountryShort,
  EmbeddingsRebuildResult,
  EmbeddingsStatus,
  Hotel,
  HotelInput,
  Page,
  ScoreInput,
} from '../types';
import { asPage } from './common';

export type KbEntity = 'countries' | 'cities' | 'hotels' | 'attractions';

export interface KbListParams {
  include_archived?: boolean;
  search?: string;
  country_id?: number;
  city_id?: number;
  page?: number;
  page_size?: number;
}

export function useKbCountries(includeArchived: boolean) {
  return useQuery({
    queryKey: ['kb', 'countries', includeArchived],
    queryFn: async () =>
      asPage(await api.get<CountryShort[] | Page<CountryShort>>('/kb/countries', { include_archived: includeArchived })).items,
  });
}
export function useKbCities(params: KbListParams, enabled = true) {
  return useQuery({
    queryKey: ['kb', 'cities', params],
    queryFn: async () => asPage(await api.get<CityShort[] | Page<CityShort>>('/kb/cities', { ...params })),
    placeholderData: keepPreviousData,
    enabled,
  });
}
export function useKbHotels(params: KbListParams) {
  return useQuery({
    queryKey: ['kb', 'hotels', params],
    queryFn: async () => asPage(await api.get<Hotel[] | Page<Hotel>>('/kb/hotels', { ...params })),
    placeholderData: keepPreviousData,
  });
}
export function useKbAttractions(params: KbListParams) {
  return useQuery({
    queryKey: ['kb', 'attractions', params],
    queryFn: async () => asPage(await api.get<Attraction[] | Page<Attraction>>('/kb/attractions', { ...params })),
    placeholderData: keepPreviousData,
  });
}

/** Чтение одного объекта для редактора. GET /api/kb/<сущность>/{id} в контракте явно не описан —
 *  при его отсутствии используем каталог (там нет архивных объектов). */
async function getWithFallback<T>(kbPath: string, catalogPath: string): Promise<T> {
  try {
    return await api.get<T>(kbPath);
  } catch {
    return await api.get<T>(catalogPath);
  }
}
export function useKbCity(id: number | null) {
  return useQuery({
    queryKey: ['kb', 'city', id],
    queryFn: () => getWithFallback<CityDetail>(`/kb/cities/${id}`, `/catalog/cities/${id}`),
    enabled: id !== null,
  });
}
export function useKbCountry(id: number | null) {
  return useQuery({
    queryKey: ['kb', 'country', id],
    queryFn: () => getWithFallback<Country>(`/kb/countries/${id}`, `/catalog/countries/${id}`),
    enabled: id !== null,
  });
}

function useInvalidateKb() {
  const qc = useQueryClient();
  return () => {
    void qc.invalidateQueries({ queryKey: ['kb'] });
    void qc.invalidateQueries({ queryKey: ['catalog'] });
  };
}

export function useSaveCountry() {
  const done = useInvalidateKb();
  return useMutation({
    mutationFn: ({ id, input }: { id: number | null; input: CountryInput }) =>
      id === null ? api.post<Country>('/kb/countries', input) : api.put<Country>(`/kb/countries/${id}`, input),
    onSuccess: done,
  });
}
export function useSaveCity() {
  const done = useInvalidateKb();
  return useMutation({
    mutationFn: ({ id, input }: { id: number | null; input: CityInput }) =>
      id === null ? api.post<CityDetail>('/kb/cities', input) : api.put<CityDetail>(`/kb/cities/${id}`, input),
    onSuccess: done,
  });
}
export function useSaveClimate() {
  const done = useInvalidateKb();
  return useMutation({
    mutationFn: ({ cityId, climate }: { cityId: number; climate: ClimateMonth[] }) =>
      api.put<void>(`/kb/cities/${cityId}/climate`, climate),
    onSuccess: done,
  });
}
export function useSaveScores() {
  const done = useInvalidateKb();
  return useMutation({
    mutationFn: ({ cityId, scores }: { cityId: number; scores: ScoreInput[] }) => api.put<void>(`/kb/cities/${cityId}/scores`, scores),
    onSuccess: done,
  });
}
export function useSaveHotel() {
  const done = useInvalidateKb();
  return useMutation({
    mutationFn: ({ id, input }: { id: number | null; input: HotelInput }) =>
      id === null ? api.post<Hotel>('/kb/hotels', input) : api.put<Hotel>(`/kb/hotels/${id}`, input),
    onSuccess: done,
  });
}
export function useSaveAttraction() {
  const done = useInvalidateKb();
  return useMutation({
    mutationFn: ({ id, input }: { id: number | null; input: AttractionInput }) =>
      id === null ? api.post<Attraction>('/kb/attractions', input) : api.put<Attraction>(`/kb/attractions/${id}`, input),
    onSuccess: done,
  });
}
export function useArchive() {
  const done = useInvalidateKb();
  return useMutation({
    mutationFn: ({ entity, id, restore }: { entity: KbEntity; id: number; restore: boolean }) =>
      api.post<void>(`/kb/${entity}/${id}/${restore ? 'restore' : 'archive'}`),
    onSuccess: done,
  });
}
export function useEmbeddingsStatus() {
  return useQuery({ queryKey: ['kb', 'embeddings'], queryFn: () => api.get<EmbeddingsStatus>('/kb/embeddings/status') });
}
export function useRebuildEmbeddings() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (onlyStale: boolean) => api.post<EmbeddingsRebuildResult>('/kb/embeddings/rebuild', { only_stale: onlyStale }),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['kb', 'embeddings'] }),
  });
}
