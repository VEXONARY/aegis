import { createContext, PropsWithChildren, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import { AppState } from 'react-native';

import { ApiError, api, ConnectedServer, getConfiguredApiBaseUrl, setApiBaseUrl, verifyExpectedServer, verifyServer, waitForServerOperations, MobileUser, SessionTokens } from './api';
import { deleteItem, getItem, setItem } from './storage';

const ACTIVE_SERVER_KEY = 'server.active.v1';
const LEGACY_ACCESS_KEY = 'session.access';
const LEGACY_REFRESH_KEY = 'session.refresh';
export type SessionRequest = <T,>(path: string, init?: RequestInit) => Promise<T>;

type StoredSession = {
  accessToken: string;
  refreshToken: string;
  user: MobileUser;
};

type SessionContextValue = {
  ready: boolean;
  user: MobileUser | null;
  server: ConnectedServer | null;
  storageNamespace: string | null;
  accessToken: string | null;
  signIn: (tokens: SessionTokens) => Promise<void>;
  connectToServer: (server: ConnectedServer) => Promise<void>;
  updateUser: (user: MobileUser) => void;
  signOut: () => Promise<void>;
  request: <T,>(path: string, init?: RequestInit) => Promise<T>;
  renewAccessToken: () => Promise<string>;
};

const SessionContext = createContext<SessionContextValue | null>(null);

function isConnectedServer(value: unknown): value is ConnectedServer {
  if (!value || typeof value !== 'object') return false;
  const server = value as Partial<ConnectedServer>;
  if (typeof server.apiBaseUrl !== 'string' || typeof server.instanceId !== 'string'
      || typeof server.apiVersion !== 'string' || server.apiCompatibility !== 1) return false;
  try {
    const parsed = new URL(server.apiBaseUrl);
    return ['https:', ...(__DEV__ ? ['http:'] : [])].includes(parsed.protocol)
      && !parsed.username && !parsed.password && !parsed.search && !parsed.hash
      && parsed.pathname.endsWith('/api') && server.instanceId.length > 0;
  } catch {
    return false;
  }
}

function fingerprint(value: string) {
  let hash = 2166136261;
  for (let index = 0; index < value.length; index += 1) {
    hash ^= value.charCodeAt(index);
    hash = Math.imul(hash, 16777619);
  }
  return (hash >>> 0).toString(36);
}

function serverSessionNamespace(server: ConnectedServer) {
  return fingerprint(`${server.apiBaseUrl}\u0000${server.instanceId}`);
}

function activeUserKey(server: ConnectedServer) {
  return `session.v2.active.${serverSessionNamespace(server)}`;
}

function sessionKey(server: ConnectedServer, userId: number) {
  return `session.v2.${serverSessionNamespace(server)}.${userId}`;
}

function parseStoredSession(raw: string | null): StoredSession | null {
  if (!raw) return null;
  try {
    const value = JSON.parse(raw) as Partial<StoredSession>;
    if (typeof value.accessToken !== 'string' || typeof value.refreshToken !== 'string'
        || !value.user || typeof value.user.id !== 'number') return null;
    return value as StoredSession;
  } catch {
    return null;
  }
}

export function SessionProvider({ children }: PropsWithChildren) {
  const [ready, setReady] = useState(false);
  const [server, setServer] = useState<ConnectedServer | null>(null);
  const [user, setUser] = useState<MobileUser | null>(null);
  const [accessToken, setAccessToken] = useState<string | null>(null);

  const saveSession = useCallback(async (target: ConnectedServer, tokens: SessionTokens) => {
    const value: StoredSession = {
      accessToken: tokens.access_token,
      refreshToken: tokens.refresh_token,
      user: tokens.user,
    };
    await setItem(sessionKey(target, tokens.user.id), JSON.stringify(value));
    await setItem(activeUserKey(target), String(tokens.user.id));
  }, []);

  const clearSession = useCallback(async (target: ConnectedServer, userId: number) => {
    await deleteItem(sessionKey(target, userId));
    const activeId = await getItem(activeUserKey(target));
    if (activeId === String(userId)) await deleteItem(activeUserKey(target));
  }, []);

  useEffect(() => {
    let active = true;
    async function restore() {
      try {
        // Las claves antiguas no identifican el servidor. Nunca se reutilizan
        // para enviar una sesión a un destino elegido después de actualizar.
        await deleteItem(LEGACY_ACCESS_KEY);
        await deleteItem(LEGACY_REFRESH_KEY);
        const rawServer = await getItem(ACTIVE_SERVER_KEY);
        let savedServer: ConnectedServer | null = null;
        if (rawServer) {
          try {
            const parsed = JSON.parse(rawServer) as unknown;
            if (isConnectedServer(parsed)) savedServer = parsed;
            else await deleteItem(ACTIVE_SERVER_KEY);
          } catch {
            await deleteItem(ACTIVE_SERVER_KEY);
          }
        }

        let activeServer = savedServer;
        if (!activeServer) {
          const configuredUrl = getConfiguredApiBaseUrl();
          if (configuredUrl) {
            try {
              activeServer = await verifyServer(configuredUrl);
              await setItem(ACTIVE_SERVER_KEY, JSON.stringify(activeServer));
            } catch {
              activeServer = null;
            }
          }
        }

        if (!activeServer) {
          setApiBaseUrl(null);
          return;
        }

        setApiBaseUrl(activeServer.apiBaseUrl);
        if (active) setServer(activeServer);
        const activeUserId = Number(await getItem(activeUserKey(activeServer)));
        const stored = Number.isInteger(activeUserId) && activeUserId > 0
          ? parseStoredSession(await getItem(sessionKey(activeServer, activeUserId)))
          : null;
        if (stored && active) {
          setUser(stored.user);
          setAccessToken(stored.accessToken);
        }

        let current: ConnectedServer;
        try {
          current = await verifyServer(activeServer.apiBaseUrl);
        } catch (error) {
          if (error instanceof ApiError && error.status > 0 && error.status < 500 && error.status !== 429) {
            await deleteItem(ACTIVE_SERVER_KEY);
            if (stored) await clearSession(activeServer, stored.user.id);
            await deleteItem(activeUserKey(activeServer));
            setApiBaseUrl(null);
            if (active) {
              setServer(null);
              setUser(null);
              setAccessToken(null);
            }
          }
          return;
        }
        if (current.instanceId !== activeServer.instanceId) {
          await deleteItem(ACTIVE_SERVER_KEY);
          if (stored) await clearSession(activeServer, stored.user.id);
          await deleteItem(activeUserKey(activeServer));
          setApiBaseUrl(null);
          if (active) {
            setServer(null);
            setUser(null);
            setAccessToken(null);
          }
          return;
        }
        if (stored) {
          try {
            const tokens = await api.refresh(stored.refreshToken);
            await saveSession(activeServer, tokens);
            if (active) {
              setUser(tokens.user);
              setAccessToken(tokens.access_token);
            }
          } catch (error) {
            if (error instanceof ApiError && error.status === 401) {
              await clearSession(activeServer, stored.user.id);
              if (active) {
                setUser(null);
                setAccessToken(null);
              }
            }
            // Una interrupción de red conserva la sesión local para poder reintentar.
          }
        }
      } finally {
        if (active) setReady(true);
      }
    }
    void restore();
    return () => { active = false; };
  }, [clearSession, saveSession]);

  const signIn = useCallback(async (tokens: SessionTokens) => {
    if (!server) throw new ApiError('Conecta primero con un servidor de Aegis.', 0);
    await saveSession(server, tokens);
    setUser(tokens.user);
    setAccessToken(tokens.access_token);
  }, [saveSession, server]);

  const connectToServer = useCallback(async (nextServer: ConnectedServer) => {
    if (!isConnectedServer(nextServer)) throw new ApiError('El servidor no pasó la validación de seguridad.', 0);
    await verifyExpectedServer(nextServer);
    if (server && server.apiBaseUrl === nextServer.apiBaseUrl && server.instanceId === nextServer.instanceId) return;

    await waitForServerOperations();
    if (server) {
      const activeUserId = Number(await getItem(activeUserKey(server)));
      const stored = Number.isInteger(activeUserId) && activeUserId > 0
        ? parseStoredSession(await getItem(sessionKey(server, activeUserId)))
        : null;
      if (stored) {
        try {
          await api.logout(stored.refreshToken, stored.accessToken);
        } catch {
          // El cambio local debe terminar aunque el servidor anterior no responda.
        }
      }
      if (stored) await clearSession(server, stored.user.id);
      await deleteItem(activeUserKey(server));
    }
    await deleteItem(LEGACY_ACCESS_KEY);
    await deleteItem(LEGACY_REFRESH_KEY);
    setUser(null);
    setAccessToken(null);
    setApiBaseUrl(nextServer.apiBaseUrl);
    await setItem(ACTIVE_SERVER_KEY, JSON.stringify(nextServer));
    setServer(nextServer);
  }, [clearSession, server]);

  useEffect(() => {
    if (!ready || server) return;
    const configuredUrl = getConfiguredApiBaseUrl() ?? '';
    if (!configuredUrl) return;

    let active = true;
    let connecting = false;
    async function reconnect() {
      if (!active || connecting) return;
      connecting = true;
      try {
        const candidate = await verifyServer(configuredUrl);
        if (active) await connectToServer(candidate);
      } catch {
        // La conexión se repite sin pedir una URL ni interrumpir el login.
      } finally {
        connecting = false;
      }
    }

    void reconnect();
    const interval = setInterval(() => void reconnect(), 15_000);
    const subscription = AppState.addEventListener('change', (state) => {
      if (state === 'active') void reconnect();
    });
    return () => {
      active = false;
      clearInterval(interval);
      subscription.remove();
    };
  }, [connectToServer, ready, server]);

  const updateUser = useCallback((nextUser: MobileUser) => {
    setUser(nextUser);
    if (!server || !accessToken) return;
    void (async () => {
      const stored = parseStoredSession(await getItem(sessionKey(server, nextUser.id)));
      if (stored) await setItem(sessionKey(server, nextUser.id), JSON.stringify({ ...stored, user: nextUser }));
    })().catch(() => undefined);
  }, [accessToken, server]);

  const signOut = useCallback(async () => {
    await waitForServerOperations();
    if (server) {
      const activeUserId = Number(await getItem(activeUserKey(server)));
      const stored = Number.isInteger(activeUserId) && activeUserId > 0
        ? parseStoredSession(await getItem(sessionKey(server, activeUserId)))
        : null;
      if (stored) {
        try {
          await api.logout(stored.refreshToken, stored.accessToken);
        } catch {
          // El cierre local también funciona si el servidor está desconectado.
        }
        await clearSession(server, stored.user.id);
      }
      await deleteItem(activeUserKey(server));
    }
    await deleteItem(LEGACY_ACCESS_KEY);
    await deleteItem(LEGACY_REFRESH_KEY);
    setUser(null);
    setAccessToken(null);
  }, [clearSession, server]);

  const request = useCallback(async <T,>(path: string, init: RequestInit = {}) => {
    if (!server || !accessToken) throw new ApiError('La sesión no está disponible. Conéctate al servidor e inicia sesión.', 0);
    const stored = parseStoredSession(await getItem(sessionKey(server, user?.id ?? -1)));
    if (!stored?.refreshToken) throw new ApiError('La sesión expiró. Inicia sesión nuevamente.', 401);
    try {
      return await api.authenticated<T>(path, init, accessToken, stored.refreshToken, async (tokens) => {
        await saveSession(server, tokens);
        setAccessToken(tokens.access_token);
        setUser(tokens.user);
      });
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        await clearSession(server, stored.user.id);
        setAccessToken(null);
        setUser(null);
      }
      throw error;
    }
  }, [accessToken, clearSession, saveSession, server, user?.id]);

  const renewAccessToken = useCallback(async () => {
    if (!server) throw new ApiError('Conecta primero con un servidor de Aegis.', 0);
    const stored = parseStoredSession(await getItem(sessionKey(server, user?.id ?? -1)));
    if (!stored?.refreshToken) throw new ApiError('La sesión expiró. Inicia sesión nuevamente.', 401);
    try {
      const tokens = await api.refresh(stored.refreshToken);
      await saveSession(server, tokens);
      setAccessToken(tokens.access_token);
      setUser(tokens.user);
      return tokens.access_token;
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) {
        await clearSession(server, stored.user.id);
        setAccessToken(null);
        setUser(null);
      }
      throw error;
    }
  }, [clearSession, saveSession, server, user?.id]);

  const storageNamespace = server && user
    ? `${serverSessionNamespace(server)}.${user.id}`
    : null;
  const value = useMemo(() => ({
    ready, user, server, storageNamespace, accessToken, signIn, connectToServer,
    updateUser, signOut, request, renewAccessToken,
  }), [ready, user, server, storageNamespace, accessToken, signIn, connectToServer, updateUser, signOut, request, renewAccessToken]);
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession() {
  const context = useContext(SessionContext);
  if (!context) throw new Error('useSession debe usarse dentro de SessionProvider.');
  return context;
}
