// Запросы МАИ (контракт 08 §2): сохранённые сравнения, пересчёт весов, способ задания весов.
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../api/client';
import type { AhpMatrixInput, AhpMatrixResult, AhpResult, WeightMode } from '../../api/types';
import { HOTEL_MATRIX_CODE, pairKey, pairsFromUpper } from './saaty';

export type PairsByMatrix = Record<string, Record<string, number>>;

export interface AhpState {
  pairs: PairsByMatrix;
  result: AhpResult | null;
  hotelUsed: boolean;
  /** Способ задания весов профиля, если сервер его сообщает. */
  weightMode?: WeightMode;
  /** Названия групп и критериев из ответа (item_names, hierarchy). */
  names: Record<string, string>;
}

type Loose = Record<string, unknown>;
const isObj = (v: unknown): v is Loose => typeof v === 'object' && v !== null;

function asMatrixResult(m: Loose): AhpMatrixResult | null {
  if (typeof m.cr !== 'number' || !isObj(m.weights)) return null;
  return {
    code: String(m.code),
    weights: m.weights as Record<string, number>,
    lambda_max: Number(m.lambda_max ?? 0),
    ci: Number(m.ci ?? 0),
    cr: m.cr,
    consistent: m.consistent !== false,
    suggestion: isObj(m.suggestion) ? (m.suggestion as unknown as AhpMatrixResult['suggestion']) : null,
  };
}

/** Ответ GET/PUT /profiles/{id}/ahp в форме контракта не зафиксирован целиком — разбираем защитно:
 *  сравнения — из matrices[].upper (или списка comparisons[]), результат — из result либо из корня. */
export function normalizeAhp(raw: unknown): AhpState {
  const pairs: PairsByMatrix = {};
  const names: Record<string, string> = {};
  const r = isObj(raw) ? raw : {};
  const hierarchy = isObj(r.hierarchy) && Array.isArray(r.hierarchy.groups) ? (r.hierarchy.groups as Loose[]) : [];
  for (const g of hierarchy.filter(isObj)) {
    if (typeof g.code === 'string' && typeof g.name === 'string') names[g.code] = g.name;
    for (const c of (Array.isArray(g.criteria) ? g.criteria : []).filter(isObj)) {
      if (typeof c.code === 'string' && typeof c.name === 'string') names[c.code] = c.name;
    }
  }
  const comparisonsBlock = isObj(r.comparisons) ? r.comparisons : null;
  const matrices: Loose[] = [
    ...(Array.isArray(r.matrices) ? (r.matrices as Loose[]) : []),
    ...(comparisonsBlock && Array.isArray(comparisonsBlock.matrices) ? (comparisonsBlock.matrices as Loose[]) : []),
  ].filter(isObj);
  for (const m of matrices) {
    if (isObj(m.item_names)) Object.assign(names, m.item_names);
    if (Array.isArray(m.items) && Array.isArray(m.upper)) {
      const code = String(m.code);
      pairs[code] = { ...(pairs[code] ?? {}), ...pairsFromUpper(m.items as string[], m.upper as number[][]) };
    }
  }
  if (Array.isArray(r.comparisons)) {
    for (const c of r.comparisons as Loose[]) {
      if (!isObj(c) || typeof c.value !== 'number') continue;
      const code = String(c.matrix_code);
      (pairs[code] ??= {})[pairKey(String(c.row_code), String(c.col_code))] = c.value;
    }
  }

  let result: AhpResult | null = null;
  const source = isObj(r.result) ? r.result : isObj(r.global_weights) ? r : null;
  if (source) {
    const resMatrices = (Array.isArray(source.matrices) ? (source.matrices as Loose[]) : [])
      .filter(isObj)
      .map(asMatrixResult)
      .filter((m): m is AhpMatrixResult => m !== null);
    if (isObj(source.global_weights)) {
      result = {
        matrices: resMatrices,
        global_weights: source.global_weights as Record<string, number>,
        consistent: source.consistent !== false && resMatrices.every((m) => m.consistent),
        names: { ...names, ...(isObj(source.names) ? (source.names as Record<string, string>) : {}), ...(isObj(r.names) ? (r.names as Record<string, string>) : {}) },
      };
    }
  }
  const hotelUsed =
    Object.keys(pairs[HOTEL_MATRIX_CODE] ?? {}).length > 0 || Boolean(result?.matrices.some((m) => m.code === HOTEL_MATRIX_CODE));
  const weightMode = r.weight_mode === 'ahp' || r.weight_mode === 'direct' ? r.weight_mode : undefined;
  return { pairs, result, hotelUsed, weightMode, names };
}

export function ahpQuery(profileId: number | null) {
  return {
    queryKey: ['profile', profileId, 'ahp'] as const,
    queryFn: async () => normalizeAhp(await api.get<unknown>(`/profiles/${profileId}/ahp`)),
    enabled: profileId !== null,
    staleTime: Infinity,
  };
}

export function useAhp(profileId: number | null) {
  return useQuery(ahpQuery(profileId));
}

/** Сохранение сравнений; ответ (полное состояние) кладётся в кэш, чтобы при возврате на шаг не показать старые ответы. */
export function useSaveAhp(profileId: number | null) {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: async (matrices: AhpMatrixInput[]) => {
      const raw = await api.put<unknown>(`/profiles/${profileId}/ahp`, { matrices });
      const state = normalizeAhp(raw);
      // Если сервер вернул только результат без сравнений — дополняем отправленными ответами.
      if (Object.keys(state.pairs).length === 0) {
        for (const m of matrices) state.pairs[m.code] = pairsFromUpper(m.items, m.upper);
        state.hotelUsed = matrices.some((m) => m.code === HOTEL_MATRIX_CODE);
      }
      const prev = qc.getQueryData<AhpState>(['profile', profileId, 'ahp']);
      qc.setQueryData<AhpState>(['profile', profileId, 'ahp'], { ...state, weightMode: state.weightMode ?? prev?.weightMode, names: { ...prev?.names, ...state.names } });
      return state.result;
    },
  });
}

export function useSetWeightMode() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, mode }: { id: number; mode: WeightMode }) => api.put<unknown>(`/profiles/${id}/weight-mode`, { mode }),
    onSuccess: (_r, v) => {
      qc.setQueryData<AhpState>(['profile', v.id, 'ahp'], (old) => (old ? { ...old, weightMode: v.mode } : old));
      void qc.invalidateQueries({ queryKey: ['profile', v.id], exact: true });
    },
  });
}
