import type { Page } from '../types';

/** Ответ-список может прийти массивом или страницей — приводим к странице (контракт 03 местами неоднозначен). */
export function asPage<T>(data: T[] | Page<T> | undefined | null): Page<T> {
  if (!data) return { items: [], total: 0, page: 1, page_size: 0 };
  if (Array.isArray(data)) return { items: data, total: data.length, page: 1, page_size: data.length };
  return data;
}

export function asList<T>(data: T[] | Page<T> | undefined | null): T[] {
  return asPage(data).items;
}

export const PAGE_SIZE = 20;
