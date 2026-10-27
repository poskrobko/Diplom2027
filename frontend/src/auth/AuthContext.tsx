import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react';
import { useQueryClient } from '@tanstack/react-query';
import { api, apiRequest, refreshTokens, session } from '../api/client';
import type { LoginInput, RegisterInput, Role, TokenPair, User } from '../api/types';
import { roleAtLeast } from './roles';

interface AuthState {
  user: User | null;
  /** true, пока восстанавливается сессия по refresh-токену при загрузке страницы. */
  initializing: boolean;
  login: (input: LoginInput) => Promise<User>;
  register: (input: RegisterInput) => Promise<User>;
  logout: () => Promise<void>;
  hasRole: (role: Role) => boolean;
}

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient();
  const [user, setUser] = useState<User | null>(null);
  const [initializing, setInitializing] = useState<boolean>(() => session.hasRefreshToken());

  useEffect(() => session.subscribe(setUser), []);

  useEffect(() => {
    if (!session.hasRefreshToken()) return;
    let cancelled = false;
    void refreshTokens().finally(() => {
      if (!cancelled) setInitializing(false);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  const login = useCallback(async (input: LoginInput) => {
    const pair = await apiRequest<TokenPair>('/auth/login', { method: 'POST', body: input, auth: false });
    queryClient.removeQueries({ predicate: (q) => q.queryKey[0] !== 'config' });
    session.setTokens(pair);
    return pair.user;
  }, [queryClient]);

  const register = useCallback(async (input: RegisterInput) => {
    const pair = await apiRequest<TokenPair>('/auth/register', { method: 'POST', body: input, auth: false });
    queryClient.removeQueries({ predicate: (q) => q.queryKey[0] !== 'config' });
    session.setTokens(pair);
    return pair.user;
  }, [queryClient]);

  const logout = useCallback(async () => {
    const refresh = session.getRefreshToken();
    try {
      if (refresh) await api.post<void>('/auth/logout', { refresh_token: refresh });
    } catch {
      /* выход выполняется локально в любом случае */
    }
    session.clear();
    queryClient.removeQueries({ predicate: (q) => q.queryKey[0] !== 'config' });
  }, [queryClient]);

  const value = useMemo<AuthState>(
    () => ({ user, initializing, login, register, logout, hasRole: (role) => roleAtLeast(user, role) }),
    [user, initializing, login, register, logout],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth(): AuthState {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth вне AuthProvider');
  return ctx;
}
