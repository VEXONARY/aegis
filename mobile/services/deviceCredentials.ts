import { deleteItem, getItem, setItem } from './storage';
import type { PostgresConnectionFields, PostgresSslMode } from './projects';

export type DeviceCredentials = {
  host: string;
  port: number;
  database: string;
  user: string;
  password: string;
  sslmode: PostgresSslMode;
};

const key = (storageNamespace: string, projectId: number) => `device.pg.${storageNamespace}.${projectId}`;

export async function saveDeviceCredentials(storageNamespace: string, projectId: number, fields: PostgresConnectionFields) {
  const value: DeviceCredentials = {
    host: fields.host.trim(),
    port: Number(fields.port),
    database: fields.maintenance_db.trim(),
    user: fields.username.trim(),
    password: fields.password,
    sslmode: fields.sslmode,
  };
  await setItem(key(storageNamespace, projectId), JSON.stringify(value));
}

export async function loadDeviceCredentials(storageNamespace: string, projectId: number): Promise<DeviceCredentials | null> {
  const raw = await getItem(key(storageNamespace, projectId));
  if (!raw) return null;
  try {
    const value = JSON.parse(raw) as DeviceCredentials;
    return value.host && value.database && value.password ? value : null;
  } catch {
    return null;
  }
}

export async function removeDeviceCredentials(storageNamespace: string, projectId: number) {
  await deleteItem(key(storageNamespace, projectId));
}
