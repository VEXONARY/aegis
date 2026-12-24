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

const key = (projectId: number) => `device.pg.${projectId}`;

export async function saveDeviceCredentials(projectId: number, fields: PostgresConnectionFields) {
  const value: DeviceCredentials = {
    host: fields.host.trim(),
    port: Number(fields.port),
    database: fields.maintenance_db.trim(),
    user: fields.username.trim(),
    password: fields.password,
    sslmode: fields.sslmode,
  };
  await setItem(key(projectId), JSON.stringify(value));
}

export async function loadDeviceCredentials(projectId: number): Promise<DeviceCredentials | null> {
  const raw = await getItem(key(projectId));
  if (!raw) return null;
  try {
    const value = JSON.parse(raw) as DeviceCredentials;
    return value.host && value.database && value.password ? value : null;
  } catch {
    return null;
  }
}

export async function removeDeviceCredentials(projectId: number) {
  await deleteItem(key(projectId));
}
