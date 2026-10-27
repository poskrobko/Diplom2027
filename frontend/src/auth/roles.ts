import type { Role, User } from '../api/types';

const ROLE_LEVEL: Record<Role, number> = { tourist: 1, expert: 2, admin: 3 };

export const ROLE_LABELS: Record<Role, string> = {
  tourist: 'Турист',
  expert: 'Эксперт',
  admin: 'Администратор',
};

/** Роль пользователя не ниже требуемой (admin ⊃ expert ⊃ tourist). */
export function roleAtLeast(user: User | null, role: Role): boolean {
  if (!user) return false;
  return ROLE_LEVEL[user.role] >= ROLE_LEVEL[role];
}
