export type MobileUser = {
  id: number;
  username: string;
  rol: string;
  email?: string | null;
  totp_enabled: boolean;
};

export type RegisterInput = {
  username: string;
  email: string;
  password: string;
  phone?: string;
};

export type MessageResponse = { detail: string };

/** true: libre; false: ya en uso; null: no se envió ese campo. */
export type Availability = { username: boolean | null; email: boolean | null };

export type SessionTokens = {
  access_token: string;
  refresh_token: string;
  expires_in: number;
  token_type: 'bearer';
  user: MobileUser;
};

export type InstanceInfo = {
  api_version: string;
  api_compatibility: number;
  instance_id: string | null;
  public_registration_enabled: boolean;
  maintenance_mode: boolean;
};

export type ConnectedServer = {
  apiBaseUrl: string;
  instanceId: string;
  apiVersion: string;
  apiCompatibility: number;
};

const configuredApiUrl = __DEV__ ? process.env.EXPO_PUBLIC_API_URL?.trim() : undefined;
function normalizeApiBaseUrl(value: string | undefined): string | null {
  if (!value) return null;
  try {
    const trimmed = value.trim();
    const parsed = new URL(trimmed);
    if (!['http:', 'https:'].includes(parsed.protocol)) return null;
    if (!parsed.hostname || parsed.username || parsed.password || parsed.search || parsed.hash) return null;
    if (!__DEV__ && parsed.protocol !== 'https:') return null;
    const path = parsed.pathname.replace(/\/+$/, '');
    const apiPath = path === '' ? '/api' : path.endsWith('/api') ? path : `${path}/api`;
    return `${parsed.origin}${apiPath}`;
  } catch {
    return null;
  }
}

let activeApiBaseUrl = __DEV__ ? normalizeApiBaseUrl(configuredApiUrl) : null;
let activeServerOperations = 0;
const serverOperationWaiters = new Set<() => void>();

/** Sin servidor activo, la app pide conexión manual y no recicla sesiones antiguas. */
export const MISSING_SERVER = 'Conecta la app con tu servidor de Aegis para continuar.';
export const INVALID_SERVER = 'Escribe una URL válida de Aegis. Las conexiones de producción requieren HTTPS con certificado válido.';
export const UNSUPPORTED_SERVER = 'Este servidor no es compatible con esta versión de Aegis.';

export function setApiBaseUrl(value: string | null) {
  activeApiBaseUrl = value ? normalizeApiBaseUrl(value) : null;
}

export function getDevelopmentApiBaseUrl() {
  return __DEV__ ? normalizeApiBaseUrl(configuredApiUrl) : null;
}

export async function trackServerOperation<T>(operation: () => Promise<T>): Promise<T> {
  activeServerOperations += 1;
  try {
    return await operation();
  } finally {
    activeServerOperations -= 1;
    if (activeServerOperations === 0) {
      serverOperationWaiters.forEach((resolve) => resolve());
      serverOperationWaiters.clear();
    }
  }
}

export function waitForServerOperations() {
  if (activeServerOperations === 0) return Promise.resolve();
  return new Promise<void>((resolve) => serverOperationWaiters.add(resolve));
}

export function apiUrl(path: string) {
  if (!activeApiBaseUrl) throw new ApiError(MISSING_SERVER, 0);
  return activeApiBaseUrl + (path.startsWith('/') ? path : `/${path}`);
}

export async function verifyServer(value: string): Promise<ConnectedServer> {
  const apiBaseUrl = normalizeApiBaseUrl(value);
  if (!apiBaseUrl) throw new ApiError(INVALID_SERVER, 0);

  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 8_000);
  let response: Response;
  try {
    response = await fetch(`${apiBaseUrl}/instance`, {
      method: 'GET',
      redirect: 'error',
      signal: controller.signal,
      headers: { Accept: 'application/json' },
    });
  } catch {
    throw new ApiError('No pudimos comprobar el servidor. Revisa la dirección y la conexión.', 0);
  } finally {
    clearTimeout(timeout);
  }

  const body = await response.json().catch(() => null) as Partial<InstanceInfo> | null;
  if (!response.ok || !body || typeof body.api_version !== 'string' || body.api_compatibility !== 1
      || typeof body.instance_id !== 'string' || !body.instance_id.trim()) {
    throw new ApiError(UNSUPPORTED_SERVER, response.status || 0);
  }
  return {
    apiBaseUrl,
    instanceId: body.instance_id,
    apiVersion: body.api_version,
    apiCompatibility: body.api_compatibility,
  };
}

export async function verifyExpectedServer(expected: ConnectedServer) {
  const actual = await verifyServer(expected.apiBaseUrl);
  if (actual.instanceId !== expected.instanceId || actual.apiCompatibility !== expected.apiCompatibility) {
    throw new ApiError('La identidad del servidor cambió. Verifica de nuevo la dirección antes de continuar.', 409);
  }
  return actual;
}

export async function withVerifiedServer<T>(server: ConnectedServer, operation: () => Promise<T>) {
  return trackServerOperation(async () => {
    await verifyExpectedServer(server);
    return operation();
  });
}

export class ApiError extends Error {
  constructor(
    message: string,
    public status: number,
    public totpRequired = false,
    /** La contraseña es correcta, pero falta confirmar el correo. */
    public emailVerificationRequired = false,
    /** Correo de la cuenta pendiente (solo llega junto a emailVerificationRequired). */
    public email = '',
  ) {
    super(message);
  }
}

async function request<T>(path: string, init?: RequestInit, accessToken?: string): Promise<T> {
  const url = apiUrl(path);
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 15_000);

  const response = await trackServerOperation(async () => {
    try {
      return await fetch(url, {
        ...init,
        redirect: 'error',
        signal: controller.signal,
        headers: {
          'Content-Type': 'application/json',
          ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
          ...init?.headers,
        },
      });
    } catch {
      throw new ApiError('No se pudo conectar con el servidor. Revisa la red y la URL de API.', 0);
    } finally {
      clearTimeout(timeout);
    }
  });

  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new ApiError(
      typeof body.detail === 'string' && body.detail ? body.detail : 'No se pudo completar la solicitud.',
      response.status,
      Boolean(body.totp_required),
      Boolean(body.email_verification_required),
      typeof body.email === 'string' ? body.email : '',
    );
  }
  return body as T;
}

export const api = {
  instanceInfo: () => request<InstanceInfo>('/instance'),
  /** Entra con el correo y la contraseña. */
  login: (email: string, password: string, code: string) =>
    request<SessionTokens>('/auth/login', {
      method: 'POST',
      body: JSON.stringify({ email, password, code }),
    }),
  /** Crea la cuenta y envía un código al correo. No inicia sesión. */
  register: (input: RegisterInput) =>
    request<MessageResponse>('/auth/register', {
      method: 'POST',
      body: JSON.stringify(input),
    }),
  /** Comprueba si un usuario y un correo están libres antes de registrarse. */
  checkAvailability: (input: { username?: string; email?: string }) =>
    request<Availability>('/auth/availability', {
      method: 'POST',
      body: JSON.stringify(input),
    }),
  verifyEmail: (email: string, code: string) =>
    request<MessageResponse & { ok: boolean }>('/auth/verify-email', {
      method: 'POST',
      body: JSON.stringify({ email, code }),
    }),
  resendCode: (email: string) =>
    request<MessageResponse>('/auth/resend-code', {
      method: 'POST',
      body: JSON.stringify({ email }),
    }),
  /** Pide un código para cambiar la contraseña (la respuesta es siempre igual). */
  forgotPassword: (email: string) =>
    request<MessageResponse>('/auth/forgot-password', {
      method: 'POST',
      body: JSON.stringify({ email }),
    }),
  /** Comprueba el código sin gastarlo, antes de pedir la contraseña nueva. */
  verifyResetCode: (email: string, code: string) =>
    request<MessageResponse & { ok: boolean }>('/auth/verify-reset-code', {
      method: 'POST',
      body: JSON.stringify({ email, code }),
    }),
  resetPassword: (email: string, code: string, password: string) =>
    request<MessageResponse & { ok: boolean }>('/auth/reset-password', {
      method: 'POST',
      body: JSON.stringify({ email, code, password }),
    }),
  refresh: (refreshToken: string) =>
    request<SessionTokens>('/auth/refresh', {
      method: 'POST',
      body: JSON.stringify({ refresh_token: refreshToken }),
    }),
  logout: (refreshToken: string, accessToken: string) =>
    request<{ ok: boolean }>('/auth/logout', {
      method: 'POST',
      headers: { Authorization: `Bearer ${accessToken}` },
      body: JSON.stringify({ refresh_token: refreshToken }),
    }),
  authenticated: async <T,>(
    path: string,
    init: RequestInit,
    accessToken: string,
    refreshToken: string,
    onRefresh: (tokens: SessionTokens) => Promise<void>,
  ): Promise<T> => {
    return trackServerOperation(async () => {
      try {
        return await request<T>(path, init, accessToken);
      } catch (error) {
        if (!(error instanceof ApiError) || error.status !== 401 || !refreshToken) throw error;
        const tokens = await api.refresh(refreshToken);
        await onRefresh(tokens);
        return request<T>(path, init, tokens.access_token);
      }
    });
  },
};
