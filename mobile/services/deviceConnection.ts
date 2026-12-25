import type { PostgresConnectionFields } from './projects';

/** Prueba la misma ruta y los mismos campos que usará pg_dump en Android. */
export async function testDevicePostgresConnection(fields: PostgresConnectionFields) {
  const native = await import('aegis-pgdump');
  return native.testConnection({
    host: fields.host.trim(),
    port: Number(fields.port),
    database: fields.maintenance_db.trim(),
    user: fields.username.trim(),
    password: fields.password,
    sslmode: fields.sslmode,
  });
}
