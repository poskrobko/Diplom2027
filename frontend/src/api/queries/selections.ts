import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../client';
import type { Page, Selection, SelectionInput, SelectionShort } from '../types';

export function useSelections(page: number) {
  return useQuery({
    queryKey: ['selections', page],
    queryFn: () => api.get<Page<SelectionShort>>('/selections', { page, page_size: 20 }),
    placeholderData: keepPreviousData,
  });
}
export function useSelection(id: number) {
  return useQuery({
    queryKey: ['selection', id],
    queryFn: () => api.get<Selection>(`/selections/${id}`),
    enabled: Number.isFinite(id),
  });
}
export function useCreateSelection() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (input: SelectionInput) => api.post<Selection>('/selections', input),
    onSuccess: (s) => {
      qc.setQueryData(['selection', s.id], s);
      void qc.invalidateQueries({ queryKey: ['selections'] });
    },
  });
}
export function useDeleteSelection() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => api.del(`/selections/${id}`),
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['selections'] }),
  });
}
