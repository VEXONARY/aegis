import * as FileSystem from 'expo-file-system/legacy';

import { apiUrl } from './api';
import type { Project } from './projects';
import type { DeviceCredentials } from './deviceCredentials';

export async function createAndUploadDeviceBackup(
  project: Project,
  credentials: DeviceCredentials,
  accessToken: string,
) {
  const native = await import('aegis-pgdump');
  const fileName = `${project.slug}_${Date.now()}.dump`;
  const result = await native.dump({
    host: credentials.host,
    port: credentials.port,
    database: credentials.database,
    user: credentials.user,
    password: credentials.password,
    sslmode: credentials.sslmode === 'disable' ? 'disable' : 'require',
  }, fileName);
  if (!result.ok || !result.path || result.bytes <= 0) {
    throw new Error(result.error || 'pg_dump no pudo crear la copia.');
  }

  try {
    const response = await FileSystem.uploadAsync(
      apiUrl(`/projects/${project.id}/device-backups`),
      result.path.startsWith('file://') ? result.path : `file://${result.path}`,
      {
        httpMethod: 'POST',
        uploadType: FileSystem.FileSystemUploadType.BINARY_CONTENT,
        headers: {
          Authorization: `Bearer ${accessToken}`,
          'Content-Type': 'application/octet-stream',
          'X-Pg-Dump-Version': await native.version(),
        },
      },
    );
    if (response.status < 200 || response.status >= 300) {
      let message = 'Aegis no pudo guardar la copia subida.';
      try {
        const body = JSON.parse(response.body) as { detail?: string };
        if (body.detail) message = body.detail;
      } catch {
        // La respuesta puede no ser JSON en caso de error de proxy.
      }
      throw new Error(message);
    }
  } finally {
    await FileSystem.deleteAsync(result.path.startsWith('file://') ? result.path : `file://${result.path}`, { idempotent: true }).catch(() => undefined);
  }
}
