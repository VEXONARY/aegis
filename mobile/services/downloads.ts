import { File, Paths } from 'expo-file-system';
import * as Sharing from 'expo-sharing';
import { Platform } from 'react-native';

import { ApiError, apiUrl, ConnectedServer, trackServerOperation, verifyExpectedServer } from '@/services/api';
import { parseServerDate } from '@/services/format';

/** dump: copia completa para restaurar; sql: script de texto legible. */
export type BackupFormat = 'dump' | 'sql';

type DownloadOptions = {
  backupId: number;
  format: BackupFormat;
  fileName: string;
  accessToken: string;
  server: ConnectedServer;
  /** Porcentaje 0–100, o null cuando el servidor no informa el tamaño. */
  onProgress?: (percent: number | null) => void;
};

/** «ventas-copia-2026-12-14-1831.dump»: legible y sin caracteres raros. */
export function backupFileName(projectSlug: string, fecha: string | null | undefined, backupId: number, format: BackupFormat) {
  const date = parseServerDate(fecha);
  if (!date) return `${projectSlug}-copia-${backupId}.${format}`;
  const pad = (value: number) => String(value).padStart(2, '0');
  const stamp = `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}-${pad(date.getHours())}${pad(date.getMinutes())}`;
  return `${projectSlug}-copia-${stamp}.${format}`;
}

/**
 * Descarga una copia y la entrega al usuario: en el navegador la guarda como
 * archivo; en iOS y Android abre el menú para guardarla o compartirla.
 */
export async function downloadBackup(options: DownloadOptions) {
  if (Platform.OS === 'web') return downloadInBrowser(options);
  return downloadOnDevice(options);
}

function downloadUrl(backupId: number, format: BackupFormat) {
  return apiUrl('/backups/' + backupId + '/download?format=' + format);
}

async function downloadInBrowser({ backupId, format, fileName, accessToken, onProgress, server }: DownloadOptions) {
  const blob = await trackServerOperation(async () => {
    await verifyExpectedServer(server);
    let response: Response;
    try {
      response = await fetch(downloadUrl(backupId, format), {
        redirect: 'error',
        headers: { Authorization: 'Bearer ' + accessToken },
      });
    } catch {
      throw new ApiError('No se pudo conectar con Aegis.', 0);
    }
    if (!response.ok) {
      const body = await response.json().catch(() => ({}));
      throw new ApiError(typeof body.detail === 'string' ? body.detail : 'No se pudo descargar la copia.', response.status);
    }

    const total = Number(response.headers.get('Content-Length')) || 0;
    const chunks: BlobPart[] = [];
    const reader = response.body?.getReader();
    if (reader) {
      let received = 0;
      for (;;) {
        const { done, value } = await reader.read();
        if (done) break;
        chunks.push(value);
        received += value.byteLength;
        onProgress?.(total > 0 ? Math.floor((received / total) * 100) : null);
      }
    } else {
      chunks.push(await response.blob());
    }
    return new Blob(chunks);
  });
  const mimeType = format === 'sql' ? 'application/sql' : 'application/octet-stream';
  const url = URL.createObjectURL(new Blob([blob], { type: mimeType }));
  try {
    const link = document.createElement('a');
    link.href = url;
    link.download = fileName;
    document.body.appendChild(link);
    link.click();
    link.remove();
  } finally {
    // Se libera después de que el navegador empiece a guardar el archivo.
    setTimeout(() => URL.revokeObjectURL(url), 10_000);
  }
}

async function downloadOnDevice({ backupId, format, fileName, accessToken, onProgress, server }: DownloadOptions) {
  let file: File | undefined;
  try {
    file = await trackServerOperation(async () => {
      await verifyExpectedServer(server);
      const controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 10 * 60_000);
      let response: Response;
      try {
        response = await fetch(downloadUrl(backupId, format), {
          redirect: 'error',
          signal: controller.signal,
          headers: { Authorization: 'Bearer ' + accessToken },
        });
      } catch {
        throw new ApiError('No se pudo conectar con Aegis.', 0);
      } finally {
        clearTimeout(timeout);
      }
      if (!response.ok) {
        const body = await response.json().catch(() => ({}));
        throw new ApiError(typeof body.detail === 'string' ? body.detail : 'No se pudo descargar la copia.', response.status);
      }
      if (!response.body) throw new ApiError('Este dispositivo no permite descargar la copia de forma segura.', 0);

      const target = new File(Paths.cache, fileName);
      if (target.exists) target.delete();
      const writer = target.writableStream().getWriter();
      const reader = response.body.getReader();
      const total = Number(response.headers.get('Content-Length')) || 0;
      let received = 0;
      try {
        for (;;) {
          const { done, value } = await reader.read();
          if (done) break;
          await writer.write(value);
          received += value.byteLength;
          onProgress?.(total > 0 ? Math.floor((received / total) * 100) : null);
        }
        await writer.close();
      } catch (error) {
        await reader.cancel().catch(() => undefined);
        await writer.abort().catch(() => undefined);
        if (target.exists) target.delete();
        throw error;
      } finally {
        reader.releaseLock();
      }
      return target;
    });
    if (!await Sharing.isAvailableAsync()) throw new Error('Este dispositivo no permite guardar o compartir archivos desde la app.');
    await Sharing.shareAsync(file.uri, {
      mimeType: format === 'sql' ? 'application/sql' : 'application/octet-stream',
      dialogTitle: 'Guardar copia de seguridad',
    });
  } finally {
    file?.delete();
  }
}
