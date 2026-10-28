// Полные рейтинги методов SAW / VIKOR (контракт 08 §1).
import { useQuery } from '@tanstack/react-query';
import { api } from '../../api/client';
import type { MethodRunResponse, RecommendationResult } from '../../api/types';

type Loose = Record<string, unknown>;

/** Ответ может прийти списком результатов или объектом { results, criteria, vikor } — приводим к объекту. */
export function normalizeMethodRun(raw: unknown, code: string): MethodRunResponse {
  const obj: Loose = Array.isArray(raw) ? { results: raw } : typeof raw === 'object' && raw !== null ? (raw as Loose) : { results: [] };
  const results = (Array.isArray(obj.results) ? (obj.results as RecommendationResult[]) : []).map((r) => ({
    ...r,
    values: r.values ?? [],
    strengths: r.strengths ?? [],
    weaknesses: r.weaknesses ?? [],
  }));
  return { ...(obj as Partial<MethodRunResponse>), code: (obj.code as string | undefined) ?? code, results } as MethodRunResponse;
}

export function useMethodRun(runId: number, code: string, enabled: boolean) {
  return useQuery({
    queryKey: ['run', runId, 'method', code],
    queryFn: async () => normalizeMethodRun(await api.get<unknown>(`/recommendations/${runId}/methods/${code}`), code),
    enabled: enabled && Number.isFinite(runId),
    staleTime: Infinity,
  });
}
