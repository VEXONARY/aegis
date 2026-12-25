import { deleteItem, getItem } from './storage';
import type { PostgresSslMode } from './projects';

export type DeviceCredentials = {
  host: string;
  port: number;
  database: string;
  user: string;
  password: string;
  sslmode: PostgresSslMode;
};

const key = (storageNamespace: string, projectId: number) => `device.pg.${storageNamespace}.${projectId}`;

/** Lee credenciales locales heredadas únicamente para migrarlas al servidor Aegis. */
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
