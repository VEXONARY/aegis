import { requireNativeModule } from 'expo';

export type DumpParams = {
  host: string;
  port: number;
  database: string;
  user: string;
  password: string;
  sslmode: 'disable' | 'allow' | 'prefer' | 'require' | 'verify-ca' | 'verify-full';
};

export type DumpResult = {
  ok: boolean;
  bytes: number;
  seconds: number;
  path: string;
  error: string | null;
};

type NativeModule = {
  version(): Promise<string>;
  dump(params: DumpParams, fileName: string): Promise<DumpResult>;
  upload(url: string, filePath: string, accessToken: string, pgDumpVersion: string): Promise<{ status: number; body: string }>;
};

const native = requireNativeModule<NativeModule>('AegisPgDump');

/** Salida de `pg_dump --version` del binario empaquetado. */
export function version(): Promise<string> {
  return native.version();
}

/** Copia con `pg_dump -Fc` a `getExternalFilesDir(null)/<fileName>`, dentro de un servicio en primer plano. */
export function dump(params: DumpParams, fileName: string): Promise<DumpResult> {
  return native.dump(params, fileName);
}

/** Sube un volcado sin seguir redirecciones que pudieran reenviar la sesión a otro origen. */
export function upload(url: string, filePath: string, accessToken: string, pgDumpVersion: string) {
  return native.upload(url, filePath, accessToken, pgDumpVersion);
}
