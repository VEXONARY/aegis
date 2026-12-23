import type { SessionRequest } from './session';

export type Project = {
  id: number;
  slug: string;
  nombre: string;
  provider: string;
  runner?: 'server' | 'device';
  account_nombre?: string | null;
  connection_masked?: string | null;
  connection_info?: {
    host?: string;
    port?: number;
    maintenance_db?: string;
    username?: string;
    sslmode?: PostgresSslMode;
    has_password?: boolean;
  };
  account_id?: number | null;
  project_ref?: string;
  schedule?: string | null;
  backup_options?: { no_owner?: boolean; no_privileges?: boolean };
  activo: boolean;
  ultimo_backup?: string | null;
  tamaño_archivo?: number | null;
};

export type BackupJob = {
  id: string;
  status: 'queued' | 'running' | 'completed' | 'failed' | 'interrupted';
  detail?: string | null;
  slug?: string;
  history_id?: number | null;
};

export type BackupHistoryItem = {
  id: number;
  fecha: string;
  tamaño_archivo?: number | null;
  resultado: string;
  detalle?: string | null;
  origen?: 'server' | 'device';
  dispositivo?: string | null;
};

export type ProjectHistory = {
  project: Project;
  rows: BackupHistoryItem[];
  stats: Record<string, unknown>;
};

export type AvailableSupabaseProject = { ref: string; name: string };

export async function listProjects(request: SessionRequest, estado: 'activos' | 'eliminados' = 'activos') {
  return request<Project[]>('/projects?estado=' + estado);
}

export type PostgresSslMode = 'disable' | 'allow' | 'prefer' | 'require' | 'verify-ca' | 'verify-full';

export type PostgresConnectionFields = {
  host: string;
  port: string;
  maintenance_db: string;
  username: string;
  password: string;
  sslmode: PostgresSslMode;
};

type ProjectWritePayload = {
  runner?: 'server' | 'device';
  connection?: string;
  connection_fields?: PostgresConnectionFields;
};

/** Campos mínimos que necesita Aegis para catalogar un ejecutor del teléfono. */
function safeProjectWritePayload<T extends ProjectWritePayload>(data: T): T | Omit<T, 'connection' | 'connection_fields'> & {
  connection_fields?: Omit<PostgresConnectionFields, 'password'>;
} {
  if (data.runner !== 'device') return data;

  const { connection: _connection, connection_fields: fields, ...safeData } = data;
  if (!fields) return safeData;
  return {
    ...safeData,
    connection_fields: {
      host: fields.host,
      port: fields.port,
      maintenance_db: fields.maintenance_db,
      username: fields.username,
      sslmode: fields.sslmode,
    },
  };
}

export async function testPostgresConnection(
  request: SessionRequest,
  data: { connection?: string; connection_fields?: PostgresConnectionFields; provider?: string; project_id?: number },
) {
  return request<{ ok: boolean; detalle: string; server_version?: string; latency_ms?: number; database?: string; host?: string }>(
    '/projects/test-connection',
    { method: 'POST', body: JSON.stringify({ provider: 'postgres', ...data }) },
  );
}

export type ConnectionState = 'conectada' | 'desconectada' | 'sin_comprobar';

export type ProjectConnection = {
  estado: ConnectionState;
  detalle: string;
  server_version?: string | null;
  latency_ms?: number | null;
};

/** Comprueba si Aegis puede conectarse ahora mismo a una base guardada. */
export async function getProjectConnection(request: SessionRequest, projectId: number) {
  return request<ProjectConnection>('/projects/' + projectId + '/connection');
}

export async function getProject(request: SessionRequest, projectId: number) {
  return request<Project>('/projects/' + projectId);
}

export async function updateProject(request: SessionRequest, projectId: number, data: {
  nombre: string;
  provider: string;
  account_id?: number | null;
  project_ref?: string;
  connection?: string;
  connection_fields?: PostgresConnectionFields;
  schedule: string;
  activo: boolean;
  backup_options?: { no_owner: boolean; no_privileges: boolean };
  runner?: 'server' | 'device';
}) {
  return request<{ ok: boolean }>('/projects/' + projectId, {
    method: 'PUT',
    body: JSON.stringify(safeProjectWritePayload(data)),
  });
}

export async function archiveProject(request: SessionRequest, projectId: number) {
  return request<{ ok: boolean }>('/projects/' + projectId, { method: 'DELETE' });
}

export async function restoreProject(request: SessionRequest, projectId: number) {
  return request<{ ok: boolean }>('/projects/' + projectId + '/restore', { method: 'POST', body: JSON.stringify({}) });
}

export async function fetchSupabaseProjects(request: SessionRequest, pat: string) {
  return request<{ available: AvailableSupabaseProject[]; existing_count: number }>('/import/fetch', {
    method: 'POST',
    body: JSON.stringify({ pat }),
  });
}

export async function importSupabaseProjects(request: SessionRequest, payload: {
  pat: string;
  account_name: string;
  selected_projects: string[];
  db_password?: string;
  pooler_mode: 'session' | 'transaction';
  test_connection: boolean;
}) {
  return request<{ created: number; errors: string[]; account_name: string }>(
    '/import/create',
    {
      method: 'POST',
      body: JSON.stringify(payload),
    },
  );
}

export async function createPostgresProject(request: SessionRequest, data: {
  slug?: string;
  nombre: string;
  connection?: string;
  connection_fields?: PostgresConnectionFields;
  schedule?: string;
  backup_options: { no_owner: boolean; no_privileges: boolean };
  runner?: 'server' | 'device';
}) {
  const payload = safeProjectWritePayload({ ...data, provider: 'postgres' });
  return request<{ id: number }>('/projects', { method: 'POST', body: JSON.stringify(payload) });
}

export async function startBackup(request: SessionRequest, projectId: number, idempotencyKey: string) {
  return request<BackupJob>('/projects/' + projectId + '/backup-jobs', {
    method: 'POST',
    headers: { 'Idempotency-Key': idempotencyKey },
    body: JSON.stringify({}),
  });
}

export async function getBackupJob(request: SessionRequest, jobId: string) {
  return request<BackupJob>('/backups/jobs/' + jobId);
}

export async function getProjectHistory(request: SessionRequest, projectId: number) {
  return request<ProjectHistory>('/projects/' + projectId + '/history');
}
