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
  instance_id: string | null;
  public_registration_enabled: boolean;
  maintenance_mode: boolean;
};

const configuredApiUrl = process.env.EXPO_PUBLIC_API_URL?.trim();
function validateApiBaseUrl(value: string | undefined): string | null {
  if (!value) return null;
  try {
    const parsed = new URL(value);
    if (!['http:', 'https:'].includes(parsed.protocol)) return null;
    if (!parsed.hostname || parsed.username || parsed.password || parsed.search || parsed.hash) return null;
    if (!__DEV__ && parsed.protocol !== 'https:') return null;
    return value.replace(/\/+$/, '');
  } catch {
    return null;
  }
}

const API_URL = validateApiBaseUrl(configuredApiUrl);
/** Error de configuración: sin dirección del servidor no se puede ni intentar la conexión. */
export const MISSING_SERVER = 'Esta versión de la app no sabe a qué servidor de Aegis conectarse. Falta configurar EXPO_PUBLIC_API_URL y volver a abrir la app.';
export const INVALID_SERVER = 'La dirección de la API no es válida. Las versiones instaladas de Aegis requieren una URL HTTPS con certificado válido.';

export function apiUrl(path: string) {
  if (!API_URL) throw new ApiError(configuredApiUrl ? INVALID_SERVER : MISSING_SERVER, 0);
  return API_URL + path;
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

  let response: Response;
  try {
    response = await fetch(url, {
      ...init,
      redirect: 'error',
      headers: {
        'Content-Type': 'application/json',
        ...(accessToken ? { Authorization: `Bearer ${accessToken}` } : {}),
        ...init?.headers,
      },
    });
  } catch {
    throw new ApiError('No se pudo conectar con el servidor. Revisa la red y la URL de API.', 0);
  }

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
    try {
      return await request<T>(path, init, accessToken);
    } catch (error) {
      if (!(error instanceof ApiError) || error.status !== 401 || !refreshToken) throw error;
      const tokens = await api.refresh(refreshToken);
      await onRefresh(tokens);
      return request<T>(path, init, tokens.access_token);
    }
  },
};
