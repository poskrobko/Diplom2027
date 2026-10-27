import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../client';
import type { CityRecommendation, Page, RecommendationRun, RunShort } from '../types';

export function useCreateRun() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (profileId: number) => api.post<RecommendationRun>('/recommendations', { profile_id: profileId }),
    onSuccess: (run) => {
      qc.setQueryData(['run', run.run_id], run);
      void qc.invalidateQueries({ queryKey: ['runs'] });
    },
  });
}
export function useRuns(page: number) {
  return useQuery({
    queryKey: ['runs', page],
    queryFn: () => api.get<Page<RunShort>>('/recommendations', { page, page_size: 20 }),
    placeholderData: keepPreviousData,
  });
}
export function useRun(runId: number) {
  return useQuery({
    queryKey: ['run', runId],
    queryFn: () => api.get<RecommendationRun>(`/recommendations/${runId}`),
    enabled: Number.isFinite(runId),
  });
}
/** Подбор внутри города — POST, но по смыслу это чтение результата расчёта, поэтому useQuery. */
export function useCityRecommendation(runId: number, cityId: number) {
  return useQuery({
    queryKey: ['run', runId, 'city', cityId],
    queryFn: () => api.post<CityRecommendation>(`/recommendations/${runId}/cities/${cityId}`),
    enabled: Number.isFinite(runId) && Number.isFinite(cityId),
    staleTime: Infinity,
    retry: false,
  });
}
