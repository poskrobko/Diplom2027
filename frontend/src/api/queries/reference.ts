import { useQuery } from '@tanstack/react-query';
import { api } from '../client';
import type { Criterion, RefItem } from '../types';

const TEN_MIN = 10 * 60_000;

export function useCriteria() {
  return useQuery({ queryKey: ['reference', 'criteria'], queryFn: () => api.get<Criterion[]>('/reference/criteria'), staleTime: TEN_MIN });
}
export function useAttractionCategories() {
  return useQuery({
    queryKey: ['reference', 'categories'],
    queryFn: () => api.get<RefItem[]>('/reference/attraction-categories'),
    staleTime: TEN_MIN,
  });
}
export function useAmenities() {
  return useQuery({ queryKey: ['reference', 'amenities'], queryFn: () => api.get<RefItem[]>('/reference/amenities'), staleTime: TEN_MIN });
}
