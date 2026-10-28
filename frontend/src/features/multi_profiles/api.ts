// Запросы раздела «Мои профили» (контракт 08 §7).
import { useMutation, useQueries, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../api/client';
import type { Profile, ProfileDiploma, ProfileShort, ProfileVersion, ProfileVersionShort } from '../../api/types';

export const PROFILE_LIMIT = 5;

/** Полные профили по списку (у ProfileShort нет весов, а они нужны для радара). */
export function useProfilesFull(list: ProfileShort[] | undefined) {
  return useQueries({
    queries: (list ?? []).map((p) => ({
      queryKey: ['profile', p.id],
      queryFn: () => api.get<ProfileDiploma>(`/profiles/${p.id}`),
    })),
  });
}

function useInvalidateProfiles() {
  const qc = useQueryClient();
  return (id?: number) => {
    void qc.invalidateQueries({ queryKey: ['profiles'] });
    if (id !== undefined) {
      void qc.invalidateQueries({ queryKey: ['profile', id] });
      void qc.invalidateQueries({ queryKey: ['profile-versions', id] });
    }
  };
}

export function useDuplicateProfile() {
  const done = useInvalidateProfiles();
  return useMutation({
    mutationFn: (id: number) => api.post<Profile>(`/profiles/${id}/duplicate`),
    onSuccess: () => done(),
  });
}

export function useDeleteProfile() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: (id: number) => api.del(`/profiles/${id}`),
    onSuccess: (_d, id) => {
      qc.removeQueries({ queryKey: ['profile', id] });
      void qc.invalidateQueries({ queryKey: ['profiles'] });
    },
  });
}

export function useProfileVersions(id: number | null) {
  return useQuery({
    queryKey: ['profile-versions', id],
    queryFn: () => api.get<ProfileVersionShort[]>(`/profiles/${id}/versions`),
    enabled: id !== null,
  });
}

export function useProfileVersion(id: number | null, no: number | null) {
  return useQuery({
    queryKey: ['profile-versions', id, no],
    queryFn: () => api.get<ProfileVersion>(`/profiles/${id}/versions/${no}`),
    enabled: id !== null && no !== null,
  });
}

export function useRestoreVersion() {
  const done = useInvalidateProfiles();
  return useMutation({
    mutationFn: ({ id, no }: { id: number; no: number }) => api.post<Profile>(`/profiles/${id}/versions/${no}/restore`),
    onSuccess: (_p, v) => done(v.id),
  });
}

export const VERSION_REASONS: Record<string, string> = {
  create: 'Создание профиля',
  edit: 'Изменение в анкете',
  learning: 'Корректировка по оценке подборки',
  restore: 'Восстановление версии',
};
