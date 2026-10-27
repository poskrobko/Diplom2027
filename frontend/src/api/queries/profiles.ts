import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../client';
import type { ParseResult, Profile, ProfileInput, ProfileShort } from '../types';

export function useProfiles(enabled = true) {
  return useQuery({ queryKey: ['profiles'], queryFn: () => api.get<ProfileShort[]>('/profiles'), enabled });
}
export function useProfile(id: number | null) {
  return useQuery({
    queryKey: ['profile', id],
    queryFn: () => api.get<Profile>(`/profiles/${id}`),
    enabled: id !== null,
  });
}
export function useSaveProfile() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ id, input }: { id: number | null; input: ProfileInput }) =>
      id === null ? api.post<Profile>('/profiles', input) : api.put<Profile>(`/profiles/${id}`, input),
    onSuccess: (profile) => {
      qc.setQueryData(['profile', profile.id], profile);
      void qc.invalidateQueries({ queryKey: ['profiles'] });
    },
  });
}
export function useParseText() {
  return useMutation({ mutationFn: (text: string) => api.post<ParseResult>('/profiles/parse-text', { text }) });
}
