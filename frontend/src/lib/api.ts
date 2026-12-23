/**
 * Cliente HTTP compartido por el sitio público y los paneles.
 *
 * - Base URL: `import.meta.env.PUBLIC_API_URL`.
 * - Errores `application/problem+json`: se normalizan en `ApiError` con el código
 *   estable (`detail`) y el `reason`, para traducirlos en `errors.ts`.
 * - Autenticación: `Authorization: Bearer <access_token>`; la cookie httpOnly del
 *   refresh viaja con `credentials: 'include'`.
 * - Listas: `{ items, next_cursor }` (cursor por id).
 */

import { translateProblem, type ProblemTranslation } from './errors';
import type { TokenResponse, UserOut } from './types';

const API_BASE = (import.meta.env.PUBLIC_API_URL ?? '').replace(/\/+$/, '');

/** URL absoluta del backend (para enlaces directos como descargas de PDF). */
export function apiUrl(path: string): string {
  return `${API_BASE}${path.startsWith('/') ? path : `/${path}`}`;
}

export interface ProblemBody {
  type?: string;
  title?: string;
  status?: number;
  detail?: string;
  reason?: string;
  entity?: string;
  errors?: unknown;
  [key: string]: unknown;
}

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly reason?: string;
  readonly body: ProblemBody;

  constructor(status: number, code: string, body: ProblemBody = {}) {
    super(code);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
    this.reason = typeof body.reason === 'string' ? body.reason : undefined;
    this.body = body;
  }

  /** Mensaje claro en español con la acción sugerida (`docs/03` §0.6). */
  get translation(): ProblemTranslation {
    return translateProblem(this.code, this.reason);
  }
}

export interface RequestOptions {
  method?: 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE';
  /** Cuerpo JSON. */
  body?: unknown;
  /** Envía el token de acceso (paneles). */
  auth?: boolean;
  /** `Idempotency-Key` para POST públicos. */
  idempotencyKey?: string;
  headers?: Record<string, string>;
  signal?: AbortSignal;
}

let accessToken: string | null = null;
let refreshInFlight: Promise<string | null> | null = null;
let sessionRestoreInFlight: Promise<TokenResponse | null> | null = null;
const ACCESS_TOKEN_STORAGE_KEY = 'emc_panel_access_token';

function storedAccessToken(): string | null {
  try { return typeof window === 'undefined' ? null : window.sessionStorage.getItem(ACCESS_TOKEN_STORAGE_KEY); }
  catch { return null; }
}

/** Guarda/limpia el token de acceso en memoria del módulo. */
export function setAccessToken(token: string | null): void {
  accessToken = token;
  try {
    if (typeof window === 'undefined') return;
    if (token) window.sessionStorage.setItem(ACCESS_TOKEN_STORAGE_KEY, token);
    else window.sessionStorage.removeItem(ACCESS_TOKEN_STORAGE_KEY);
  } catch { /* El panel sigue funcionando si el navegador deshabilita sessionStorage. */ }
}

export function getAccessToken(): string | null {
  return accessToken;
}

async function refreshAccessToken(): Promise<string | null> {
  if (refreshInFlight) return refreshInFlight;
  refreshInFlight = (async () => {
    try {
      const response = await fetch(apiUrl('/v1/auth/refresh'), {
        method: 'POST',
        headers: { Accept: 'application/json' },
        credentials: 'include',
      });
      if (!response.ok) return null;
      const payload = (await response.json()) as { access_token?: string };
      if (typeof payload.access_token !== 'string') return null;
      setAccessToken(payload.access_token);
      return payload.access_token;
    } catch {
      return null;
    } finally {
      refreshInFlight = null;
    }
  })();
  return refreshInFlight;
}

/** Realiza una llamada a la API y normaliza errores y respuestas. */
export async function apiFetch<T>(path: string, options: RequestOptions = {}): Promise<T> {
  const { method = 'GET', body, auth = false, idempotencyKey, headers: extraHeaders, signal } = options;

  const headers: Record<string, string> = {
    Accept: 'application/json, application/problem+json',
    ...extraHeaders,
  };
  if (body !== undefined) headers['Content-Type'] = 'application/json';
  if (auth && accessToken) headers['Authorization'] = `Bearer ${accessToken}`;
  if (idempotencyKey) headers['Idempotency-Key'] = idempotencyKey;

  let response: Response;
  try {
    response = await fetch(apiUrl(path), {
      method,
      headers,
      body: body === undefined ? undefined : JSON.stringify(body),
      credentials: 'include',
      signal,
    });
  } catch {
    throw new ApiError(0, 'network_error');
  }

  if (response.status === 401 && auth && !path.startsWith('/v1/auth/')) {
    const refreshed = await refreshAccessToken();
    if (refreshed) {
      headers.Authorization = `Bearer ${refreshed}`;
      try {
        response = await fetch(apiUrl(path), {
          method,
          headers,
          body: body === undefined ? undefined : JSON.stringify(body),
          credentials: 'include',
          signal,
        });
      } catch {
        throw new ApiError(0, 'network_error');
      }
    }
  }

  if (response.status === 204) return undefined as T;

  const contentType = response.headers.get('content-type') ?? '';
  const isJson = contentType.includes('json');

  if (!response.ok) {
    const problem = isJson ? ((await response.json().catch(() => ({}))) as ProblemBody) : {};
    const code =
      typeof problem.detail === 'string' && problem.detail.length > 0
        ? problem.detail
        : response.status === 429
          ? 'rate_limited'
          : `http_${response.status}`;
    throw new ApiError(response.status, code, problem);
  }

  return (isJson ? await response.json() : await response.text()) as T;
}

/** Descarga un archivo (PDF, CSV, plantilla) como blob. */
export async function apiDownload(
  path: string,
  options: RequestOptions = {},
): Promise<{ blob: Blob; filename: string | null }> {
  const { method = 'GET', auth = false, headers: extraHeaders } = options;
  const headers: Record<string, string> = { ...extraHeaders };
  if (auth && accessToken) headers['Authorization'] = `Bearer ${accessToken}`;

  let response: Response;
  try {
    response = await fetch(apiUrl(path), { method, headers, credentials: 'include' });
  } catch {
    throw new ApiError(0, 'network_error');
  }

  if (response.status === 401 && auth) {
    // Mismo refresco que `apiFetch`: una descarga con el access token vencido no
    // debe mandar al usuario al login (`docs/09` §18).
    const refreshed = await refreshAccessToken();
    if (refreshed) {
      headers['Authorization'] = `Bearer ${refreshed}`;
      try {
        response = await fetch(apiUrl(path), { method, headers, credentials: 'include' });
      } catch {
        throw new ApiError(0, 'network_error');
      }
    }
  }

  if (!response.ok) {
    const contentType = response.headers.get('content-type') ?? '';
    const problem = contentType.includes('json')
      ? ((await response.json().catch(() => ({}))) as ProblemBody)
      : {};
    const code =
      typeof problem.detail === 'string' && problem.detail.length > 0
        ? problem.detail
        : `http_${response.status}`;
    throw new ApiError(response.status, code, problem);
  }

  const disposition = response.headers.get('content-disposition');
  const match = disposition?.match(/filename\*?=(?:UTF-8'')?"?([^";]+)"?/i);
  return { blob: await response.blob(), filename: match ? decodeURIComponent(match[1]) : null };
}

/** Subida multipart validada por la API (archivos a R2, `docs/08`). */
export async function apiUpload<T>(
  path: string,
  file: File,
  fields: Record<string, string> = {},
): Promise<T> {
  const form = new FormData();
  form.append('file', file);
  for (const [name, value] of Object.entries(fields)) form.append(name, value);
  const send = async (token: string | null): Promise<Response> =>
    fetch(apiUrl(path), {
      method: 'POST',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      credentials: 'include',
      body: form,
    });
  let response: Response;
  try {
    response = await send(accessToken);
    if (response.status === 401) {
      const refreshed = await refreshAccessToken();
      if (refreshed) response = await send(refreshed);
    }
  } catch {
    throw new ApiError(0, 'network_error');
  }
  if (!response.ok) {
    const contentType = response.headers.get('content-type') ?? '';
    const problem = contentType.includes('json')
      ? ((await response.json().catch(() => ({}))) as ProblemBody)
      : {};
    const code =
      typeof problem.detail === 'string' && problem.detail.length > 0
        ? problem.detail
        : `http_${response.status}`;
    throw new ApiError(response.status, code, problem);
  }
  return (await response.json()) as T;
}

/** Atajos tipados. */
export const apiGet = <T,>(path: string, options?: RequestOptions): Promise<T> =>
  apiFetch<T>(path, { ...options, method: 'GET' });
export const apiPost = <T,>(path: string, body?: unknown, options?: RequestOptions): Promise<T> =>
  apiFetch<T>(path, { ...options, method: 'POST', body });
export const apiPatch = <T,>(path: string, body?: unknown, options?: RequestOptions): Promise<T> =>
  apiFetch<T>(path, { ...options, method: 'PATCH', body });
export const apiPut = <T,>(path: string, body?: unknown, options?: RequestOptions): Promise<T> =>
  apiFetch<T>(path, { ...options, method: 'PUT', body });
export const apiDelete = <T,>(path: string, options?: RequestOptions): Promise<T> =>
  apiFetch<T>(path, { ...options, method: 'DELETE' });

/** Restaura la sesión una sola vez incluso si React remonta el panel durante el arranque. */
export function restoreSession(): Promise<TokenResponse | null> {
  if (sessionRestoreInFlight) return sessionRestoreInFlight;
  const restoring = (async (): Promise<TokenResponse | null> => {
    // 1) Refresco con la cookie httpOnly. Pasa por el mismo candado que los 401
    //    de `apiFetch`, para que nunca salgan dos rotaciones de la cookie a la vez.
    // 2) Si el refresco falla (cookie ausente o inválida), se intenta con el token
    //    guardado en esta pestaña antes de volver al login (`docs/09` §18).
    const candidates = [await refreshAccessToken(), storedAccessToken()];
    for (const token of candidates) {
      if (!token) continue;
      setAccessToken(token);
      try {
        const user = await apiGet<UserOut>('/v1/auth/me', { auth: true });
        return { access_token: token, token_type: 'bearer', expires_in: 0, user };
      } catch (error) {
        if (!(error instanceof ApiError) || error.status !== 401) throw error;
      }
    }
    setAccessToken(null);
    return null;
  })().finally(() => { sessionRestoreInFlight = null; });
  sessionRestoreInFlight = restoring;
  return restoring;
}

/** Página de listas con cursor (`docs/04` §6). */
export interface Page<T> {
  items: T[];
  next_cursor: number | null;
}

/** Recorre todas las páginas de una lista por cursor (con tope de seguridad). */
export async function fetchAllPages<T>(
  path: string,
  options: RequestOptions = {},
  maxPages = 40,
): Promise<T[]> {
  const all: T[] = [];
  let cursor: number | null = null;
  for (let page = 0; page < maxPages; page += 1) {
    const separator = path.includes('?') ? '&' : '?';
    const url: string = cursor === null ? path : `${path}${separator}cursor=${cursor}`;
    const result: Page<T> = await apiGet<Page<T>>(url, options);
    all.push(...(result.items ?? []));
    cursor = result.next_cursor ?? null;
    if (cursor === null) break;
  }
  return all;
}

/** Prefijo de superficie por rol (`docs/04` §5): administrador o ejecutivo. */
export function apiPrefix(user: { role: string } | null | undefined): string {
  return user?.role === 'admin' ? '/v1/admin' : '/v1/exec';
}
