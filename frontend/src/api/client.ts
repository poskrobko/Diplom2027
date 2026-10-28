// HTTP-клиент к серверу (контракт 03 §0, 06-security §1).
// access-токен хранится только в памяти, refresh — в localStorage (компромисс курсовой;
// в промышленной эксплуатации — httpOnly-cookie). При 401 выполняется один refresh и повтор запроса.
import type { ApiErrorBody, TokenPair, User } from './types';

export const API_BASE = '/api';
const REFRESH_KEY = 'tourpodbor.refresh_token';

const STATUS_TEXT: Record<number, string> = {
  0: 'Сервер недоступен. Проверьте подключение и повторите попытку.',
  400: 'Запрос не может быть выполнен',
  401: 'Требуется вход в систему',
  403: 'Недостаточно прав для этого действия',
  404: 'Не найдено',
  409: 'Конфликт данных',
  422: 'Проверьте правильность заполнения полей',
  429: 'Слишком много попыток, повторите позже',
  500: 'Внутренняя ошибка сервера',
  502: 'Сервер временно недоступен',
  503: 'Сервис временно недоступен',
  504: 'Сервер не ответил вовремя',
};

export class ApiError extends Error {
  readonly status: number;
  readonly code?: string;
  readonly fields?: Record<string, string>;

  constructor(status: number, detail: string, code?: string, fields?: Record<string, string>) {
    super(detail);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.fields = fields;
  }
}

/** Текст ошибки для показа пользователю. */
export function errorText(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error instanceof Error && error.message) return 'Ошибка: ' + error.message;
  return 'Неизвестная ошибка';
}

// ---------- Хранилище токенов ----------
let accessToken: string | null = null;
type SessionListener = (user: User | null) => void;
const listeners = new Set<SessionListener>();

function readRefresh(): string | null {
  try {
    return window.localStorage.getItem(REFRESH_KEY);
  } catch {
    return null;
  }
}
function writeRefresh(token: string | null) {
  try {
    if (token) window.localStorage.setItem(REFRESH_KEY, token);
    else window.localStorage.removeItem(REFRESH_KEY);
  } catch {
    /* хранилище недоступно (приватный режим) — сессия живёт до перезагрузки */
  }
}

export const session = {
  hasRefreshToken: () => readRefresh() !== null,
  getRefreshToken: readRefresh,
  setTokens(pair: TokenPair) {
    accessToken = pair.access_token;
    writeRefresh(pair.refresh_token);
    listeners.forEach((l) => l(pair.user));
  },
  clear() {
    accessToken = null;
    writeRefresh(null);
    listeners.forEach((l) => l(null));
  },
  subscribe(listener: SessionListener) {
    listeners.add(listener);
    return () => {
      listeners.delete(listener);
    };
  },
};

// ---------- Разбор ошибок ----------
type FastApiValidationItem = { loc?: (string | number)[]; msg?: string };

async function parseError(response: Response): Promise<ApiError> {
  let body: unknown;
  try {
    body = await response.json();
  } catch {
    body = null;
  }
  const fallback = STATUS_TEXT[response.status] ?? `Ошибка ${response.status}`;
  if (body && typeof body === 'object' && 'detail' in body) {
    const b = body as ApiErrorBody & { detail: unknown };
    if (typeof b.detail === 'string') {
      return new ApiError(response.status, b.detail, b.code, b.fields ?? undefined);
    }
    // Стандартный формат FastAPI на случай, если сервер не переопределил обработчик 422.
    if (Array.isArray(b.detail)) {
      const fields: Record<string, string> = {};
      for (const item of b.detail as FastApiValidationItem[]) {
        const path = (item.loc ?? []).filter((p) => p !== 'body').join('.');
        if (path && item.msg) fields[path] = item.msg;
      }
      return new ApiError(response.status, fallback, 'validation_error', fields);
    }
  }
  return new ApiError(response.status, fallback);
}

// ---------- Обновление токенов ----------
let refreshInFlight: Promise<boolean> | null = null;

/** Обновить пару токенов по refresh-токену. Параллельные вызовы объединяются. */
export function refreshTokens(): Promise<boolean> {
  if (refreshInFlight) return refreshInFlight;
  const token = readRefresh();
  if (!token) return Promise.resolve(false);
  refreshInFlight = (async () => {
    try {
      const response = await fetch(`${API_BASE}/auth/refresh`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({ refresh_token: token }),
      });
      if (!response.ok) {
        // Сервер ответил отказом — сессия недействительна. Сетевые ошибки сессию не сбрасывают.
        if (response.status === 401 || response.status === 403 || response.status === 400) session.clear();
        return false;
      }
      session.setTokens((await response.json()) as TokenPair);
      return true;
    } catch {
      return false;
    } finally {
      refreshInFlight = null;
    }
  })();
  return refreshInFlight;
}

// ---------- Запрос ----------
export type Query = Record<string, string | number | boolean | null | undefined>;

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE';
  body?: unknown;
  /** Тело как есть (FormData для загрузки файла) — Content-Type выставляет браузер. */
  formData?: FormData;
  query?: Query;
  signal?: AbortSignal;
  /** false — не подставлять токен и не пытаться обновить его (вход, регистрация). */
  auth?: boolean;
}

export function buildUrl(path: string, query?: Query): string {
  const params = new URLSearchParams();
  if (query) {
    for (const [key, value] of Object.entries(query)) {
      if (value === undefined || value === null || value === '') continue;
      params.set(key, String(value));
    }
  }
  const qs = params.toString();
  return `${API_BASE}${path}${qs ? `?${qs}` : ''}`;
}

async function send(path: string, options: RequestOptions): Promise<Response> {
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (options.body !== undefined && !options.formData) headers['Content-Type'] = 'application/json';
  if (options.auth !== false && accessToken) headers.Authorization = `Bearer ${accessToken}`;
  try {
    return await fetch(buildUrl(path, options.query), {
      method: options.method ?? 'GET',
      headers,
      body: options.formData ?? (options.body !== undefined ? JSON.stringify(options.body) : undefined),
      signal: options.signal,
    });
  } catch (e) {
    if (e instanceof DOMException && e.name === 'AbortError') throw e;
    throw new ApiError(0, STATUS_TEXT[0]);
  }
}

/** Запрос с повтором после обновления токенов; ошибки разбираются в ApiError. */
async function sendChecked(path: string, options: RequestOptions): Promise<Response> {
  let response = await send(path, options);
  if (response.status === 401 && options.auth !== false && readRefresh()) {
    const refreshed = await refreshTokens();
    if (refreshed) response = await send(path, options);
  }
  if (!response.ok) {
    const error = await parseError(response);
    if (response.status === 401 && options.auth !== false) session.clear();
    throw error;
  }
  return response;
}

/** Скачать файл с авторизацией (шаблоны импорта): имя берётся из Content-Disposition. */
export async function apiDownload(path: string, query: Query | undefined, fallbackName: string): Promise<void> {
  const response = await sendChecked(path, { query });
  const blob = await response.blob();
  const disposition = response.headers.get('Content-Disposition') ?? '';
  const match = /filename\*?=(?:UTF-8'')?"?([^";]+)"?/i.exec(disposition);
  const name = match ? decodeURIComponent(match[1]) : fallbackName;
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export async function apiRequest<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const response = await sendChecked(path, options);
  if (response.status === 204) return undefined as T;
  const text = await response.text();
  return (text ? JSON.parse(text) : undefined) as T;
}

export const api = {
  get: <T>(path: string, query?: Query, signal?: AbortSignal) => apiRequest<T>(path, { query, signal }),
  post: <T>(path: string, body?: unknown, signal?: AbortSignal) => apiRequest<T>(path, { method: 'POST', body: body ?? {}, signal }),
  put: <T>(path: string, body: unknown) => apiRequest<T>(path, { method: 'PUT', body }),
  patch: <T>(path: string, body: unknown) => apiRequest<T>(path, { method: 'PATCH', body }),
  del: <T = void>(path: string) => apiRequest<T>(path, { method: 'DELETE' }),
  upload: <T>(path: string, formData: FormData, query?: Query) => apiRequest<T>(path, { method: 'POST', formData, body: {}, query }),
};
