import type { FieldValues, Path, UseFormSetError } from 'react-hook-form';
import { ApiError } from '../api/client';

/** Переносит ошибки полей из ответа 422 ({fields: {"constraints.month": "..."}}) в форму. */
export function applyServerErrors<T extends FieldValues>(error: unknown, setError: UseFormSetError<T>, known: readonly string[]): boolean {
  if (!(error instanceof ApiError) || !error.fields) return false;
  let applied = false;
  for (const [path, message] of Object.entries(error.fields)) {
    if (known.includes(path)) {
      setError(path as Path<T>, { type: 'server', message });
      applied = true;
    }
  }
  return applied;
}

/** Пустая строка из числового поля → null. */
export function numOrNull(value: unknown): number | null {
  if (value === '' || value === null || value === undefined) return null;
  const n = typeof value === 'number' ? value : Number(String(value).replace(',', '.'));
  return Number.isFinite(n) ? n : null;
}
