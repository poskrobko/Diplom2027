import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../client';
import type { AdminCriterion, AiLogEntry, AiLogStats, Backup, Page, Role, SystemInfo, User } from '../types';

export function useAdminUsers(params: { search?: string; role?: string; page: number }) {
  return useQuery({
    queryKey: ['admin', 'users', params],
    queryFn: () => api.get<Page<User>>('/admin/users', { ...params, page_size: 20 }),
    placeholderData: keepPreviousData,
  });
}
export function useUpdateUser() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, patch }: { id: number; patch: { role?: Role; is_active?: boolean } }) =>
      api.patch<User>(`/admin/users/${id}`, patch),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['admin', 'users'] }),
  });
}
export function useAdminCriteria() {
  return useQuery({ queryKey: ['admin', 'criteria'], queryFn: () => api.get<AdminCriterion[]>('/admin/criteria') });
}
export function useUpdateCriterion() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ code, patch }: { code: string; patch: { name?: string; description?: string; is_active?: boolean } }) =>
      api.patch<AdminCriterion>(`/admin/criteria/${code}`, patch),
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['admin', 'criteria'] });
      void qc.invalidateQueries({ queryKey: ['reference', 'criteria'] });
    },
  });
}
export function useAiLog(params: { operation?: string; status?: string; page: number }) {
  return useQuery({
    queryKey: ['admin', 'ai-log', params],
    queryFn: () => api.get<Page<AiLogEntry>>('/admin/ai-log', { ...params, page_size: 20 }),
    placeholderData: keepPreviousData,
  });
}
export function useAiLogStats() {
  return useQuery({ queryKey: ['admin', 'ai-log-stats'], queryFn: () => api.get<AiLogStats>('/admin/ai-log/stats') });
}
export function useBackups() {
  return useQuery({ queryKey: ['admin', 'backups'], queryFn: () => api.get<Backup[]>('/admin/backups') });
}
export function useCreateBackup() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.post<Backup>('/admin/backups'),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['admin', 'backups'] }),
  });
}
export function useSystemInfo() {
  return useQuery({ queryKey: ['admin', 'system'], queryFn: () => api.get<SystemInfo>('/admin/system') });
}
