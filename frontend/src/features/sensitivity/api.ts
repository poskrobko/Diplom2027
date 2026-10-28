// Анализ чувствительности и «Что если» (контракт 08 §3).
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { api } from '../../api/client';
import type { SensitivityResult, WhatIfResponse } from '../../api/types';

export function useSensitivity(runId: number, method: string) {
  return useQuery({
    queryKey: ['run', runId, 'sensitivity', method],
    queryFn: () => api.get<SensitivityResult>(`/recommendations/${runId}/sensitivity`, { method }),
    enabled: Number.isFinite(runId),
    staleTime: Infinity,
    retry: false,
  });
}

/** Пересчёт рейтинга по изменённым весам; прежний ответ остаётся на экране, пока считается новый. */
export function useWhatIf(runId: number, method: string, weights: Record<string, number> | null) {
  return useQuery({
    queryKey: ['run', runId, 'what-if', method, weights],
    queryFn: ({ signal }) => api.post<WhatIfResponse>(`/recommendations/${runId}/what-if`, { weights, method }, signal),
    enabled: weights !== null && Number.isFinite(runId),
    placeholderData: keepPreviousData,
    staleTime: Infinity,
    retry: false,
  });
}

/** Названия городов из ответа (словарь или список) — с запасным вариантом из запуска. */
export function cityNamesOf(result: SensitivityResult | undefined): Map<number, string> {
  const map = new Map<number, string>();
  const src = result?.cities ?? result?.city_names;
  if (Array.isArray(src)) for (const c of src) map.set(c.id, c.name);
  else if (src) for (const [id, name] of Object.entries(src)) map.set(Number(id), name);
  return map;
}
