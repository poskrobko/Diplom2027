import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { api } from '../client';
import type { CityDetail, CityShort, Country, CountryShort, Page } from '../types';

export function useCountries() {
  return useQuery({ queryKey: ['catalog', 'countries'], queryFn: () => api.get<CountryShort[]>('/catalog/countries') });
}
export function useCountry(id: number) {
  return useQuery({
    queryKey: ['catalog', 'country', id],
    queryFn: () => api.get<Country>(`/catalog/countries/${id}`),
    enabled: Number.isFinite(id),
  });
}
export interface CitySearch {
  country_id?: number;
  search?: string;
  page?: number;
  page_size?: number;
}
export function useCatalogCities(params: CitySearch, enabled = true) {
  return useQuery({
    queryKey: ['catalog', 'cities', params],
    queryFn: () => api.get<Page<CityShort>>('/catalog/cities', { ...params }),
    placeholderData: keepPreviousData,
    enabled,
  });
}
export function useCity(id: number) {
  return useQuery({
    queryKey: ['catalog', 'city', id],
    queryFn: () => api.get<CityDetail>(`/catalog/cities/${id}`),
    enabled: Number.isFinite(id),
  });
}
