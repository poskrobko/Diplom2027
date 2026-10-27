import { useQuery } from '@tanstack/react-query';
import { api } from '../client';
import type { AppConfig, Health } from '../types';

/** Конфигурация по умолчанию, пока /api/config не ответил (или недоступен). */
export const COURSEWORK_CONFIG: AppConfig = { edition: 'coursework', features: {}, methods: ['topsis'] };

export function useAppConfigQuery() {
  return useQuery({
    queryKey: ['config'],
    queryFn: () => api.get<AppConfig>('/config'),
    staleTime: Infinity,
    retry: 1,
  });
}

export function useHealth(enabled = true) {
  return useQuery({
    queryKey: ['health'],
    queryFn: () => api.get<Health>('/health'),
    enabled,
    staleTime: 30_000,
    retry: false,
  });
}
