import * as FileSystem from 'expo-file-system/legacy';

import { apiUrl, trackServerOperation } from './api';
import type { Project } from './projects';
import type { DeviceCredentials } from './deviceCredentials';

export async function createAndUploadDeviceBackup(
  project: Project,
  credentials: DeviceCredentials,
  accessToken: string,
  storageNamespace: string,
  idempotencyKey: string,
) {
  await trackServerOperation(async () => {
    const uploadUrl = apiUrl(`/projects/${project.id}/device-backups`);
    const native = await import('aegis-pgdump');
    const safeNamespace = storageNamespace.replace(/[^a-zA-Z0-9_-]/g, '_');
    const fileName = `${safeNamespace}_${project.slug}_${Date.now()}.dump`;
    const result = await native.dump({
      host: credentials.host,
      port: credentials.port,
      database: credentials.database,
      user: credentials.user,
      password: credentials.password,
      sslmode: credentials.sslmode,
    }, fileName);
    if (!result.ok || !result.path || result.bytes <= 0) {
      throw new Error(result.error || 'pg_dump no pudo crear la copia.');
    }

    try {
      const upload = await native.upload(
        uploadUrl,
        result.path.replace(/^file:\/\//, ''),
        accessToken,
        await native.version(),
        idempotencyKey,
      );
      if (upload.status < 200 || upload.status >= 300) {
        let message = 'Aegis no pudo guardar la copia subida.';
        try {
          const body = JSON.parse(upload.body) as { detail?: string };
          if (body.detail) message = body.detail;
        } catch {
          // La respuesta puede no ser JSON en caso de error de proxy.
        }
        throw new Error(message);
      }
    } finally {
      await FileSystem.deleteAsync(result.path.startsWith('file://') ? result.path : `file://${result.path}`, { idempotent: true }).catch(() => undefined);
    }
  });
}
