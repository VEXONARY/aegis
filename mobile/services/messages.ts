import { ApiError, MISSING_SERVER } from './api';

// Detecta textos del servidor que no conviene mostrar tal cual a una persona.
const TECHNICAL = /(traceback|psycopg|sqlstate|errno|exception|pg_dump|pg_restore|stack|\{|\}|::|0x[0-9a-f]+|https?:\/\/)/i;

function looksHuman(text: string) {
  return text.length > 0 && text.length <= 160 && !TECHNICAL.test(text);
}

/** Convierte cualquier error en un mensaje claro y accionable. */
export function friendlyError(error: unknown, fallback = 'Algo no salió bien. Inténtalo de nuevo.'): string {
  if (error instanceof ApiError) {
    const detail = error.message?.trim() ?? '';
    switch (true) {
      case error.status === 0 && detail === MISSING_SERVER:
        return MISSING_SERVER;
      case error.status === 0:
        return 'No pudimos comunicarnos con Aegis. Revisa tu conexión a internet e inténtalo de nuevo.';
      case error.status === 401:
        return looksHuman(detail) ? detail : 'Tu sesión terminó. Vuelve a iniciar sesión.';
      case error.status === 403:
        return 'Tu cuenta no tiene permiso para hacer esto.';
      case error.status === 404:
        return 'No encontramos esta información. Puede que se haya archivado.';
      case error.status === 409:
        return looksHuman(detail) ? detail : fallback;
      case error.status === 429:
        return looksHuman(detail) ? detail : 'Hiciste varios intentos seguidos. Espera un minuto y vuelve a probar.';
      case error.status === 503 && looksHuman(detail):
        return detail;
      case error.status >= 500:
        return 'Aegis tuvo un problema al procesar tu solicitud. Inténtalo de nuevo en unos minutos.';
      default:
        return looksHuman(detail) ? detail : fallback;
    }
  }
  // Solo los Error que lanza la propia app traen un texto pensado para el usuario;
  // TypeError, ReferenceError, etc. son fallos de programación.
  if (error instanceof Error && error.name === 'Error' && looksHuman(error.message)) return error.message;
  return fallback;
}

const CONNECTION_HINTS: [RegExp, string][] = [
  [/direcciones privadas o internas/i, 'Aegis bloqueó esta red porque no está autorizada. El administrador debe añadir su rango a CONNECTION_ALLOWED_NETWORKS. 127.0.0.1 apunta al contenedor de Aegis, no al PC ni al teléfono.'],
  [/caracteres no permitidos|host no es válido|modo de seguridad de la conexión/i, 'Revisa los datos de la conexión: hay caracteres que no se pueden usar.'],
  [/password authentication failed|contraseña|autenticaci/i, 'El usuario o la contraseña no son correctos.'],
  [/could not translate host|name or service not known|getaddrinfo|nodename|no such host|resolver/i, 'No encontramos ese servidor. Revisa la dirección.'],
  [/timed? ?out|tiempo de espera|timeout/i, 'El servidor tardó demasiado en responder. Comprueba que esté encendido y accesible desde el ejecutor elegido.'],
  [/connection refused|rechaz/i, 'El servidor rechazó la conexión. Revisa la dirección y el puerto.'],
  [/database .* does not exist|no existe la base|does not exist/i, 'El servidor no tiene una base con ese nombre.'],
  [/pg_hba|no permitido|not allowed|permission denied/i, 'El servidor no permite el acceso desde Aegis. Pide a quien lo administra que lo autorice.'],
  [/ssl|tls|certificate|certificado/i, 'El servidor pide otra configuración de seguridad. Prueba otra opción en «Seguridad de la conexión».'],
];

/** Traduce el detalle de una prueba de conexión a lenguaje sencillo. */
export function friendlyConnectionProblem(detail?: string | null) {
  const text = detail ?? '';
  const match = CONNECTION_HINTS.find(([pattern]) => pattern.test(text));
  return match ? match[1] : 'No pudimos conectar con tu base. Revisa los datos e inténtalo de nuevo.';
}

/** Explica en lenguaje sencillo por qué falló una copia. */
export function friendlyBackupProblem(detail?: string | null) {
  const text = detail ?? '';
  if (/espacio|space|disk/i.test(text)) return 'No había espacio suficiente para guardar la copia.';
  if (/timed? ?out|tiempo/i.test(text)) return 'La copia tardó demasiado y se detuvo. Inténtalo de nuevo en otro momento.';
  if (/lock|en curso|already running/i.test(text)) return 'Ya había otra copia en marcha para esta base.';
  const connection = CONNECTION_HINTS.find(([pattern]) => pattern.test(text));
  if (connection) return connection[1];
  return looksHuman(text) ? text : 'No pudimos completar la copia. Inténtalo de nuevo.';
}

/** Devuelve el detalle técnico solo si aporta algo distinto al mensaje amigable. */
export function technicalDetail(detail: string | null | undefined, friendly: string) {
  const text = detail?.trim();
  return text && text !== friendly ? text : undefined;
}
