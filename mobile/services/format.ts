/** Las fechas del servidor pueden venir sin zona horaria; se interpretan como UTC. */
export function parseServerDate(value?: string | null): Date | null {
  if (!value) return null;
  // PostgreSQL devuelve «2026-12-14 22:01:44.95+00»: se pasa a ISO («…T…+00:00»).
  let text = value.trim().replace(' ', 'T');
  const zone = /([+-])(\d{2}):?(\d{2})?$/.exec(text);
  if (zone && text.includes('T') && zone.index > text.indexOf('T')) {
    text = text.slice(0, zone.index) + `${zone[1]}${zone[2]}:${zone[3] ?? '00'}`;
  } else if (!/Z$/i.test(text)) {
    text += 'Z';
  }
  const date = new Date(text);
  return Number.isNaN(date.valueOf()) ? null : date;
}

export function formatDateTime(value?: string | null) {
  const date = parseServerDate(value);
  if (!date) return value ?? '';
  return new Intl.DateTimeFormat('es', { dateStyle: 'medium', timeStyle: 'short' }).format(date);
}

/** «hace 5 minutos», «ayer», «hace 3 días»… */
export function formatRelative(value?: string | null) {
  const date = parseServerDate(value);
  if (!date) return '';
  const seconds = Math.round((Date.now() - date.valueOf()) / 1000);
  if (seconds < 60) return 'hace un momento';
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return minutes === 1 ? 'hace 1 minuto' : `hace ${minutes} minutos`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return hours === 1 ? 'hace 1 hora' : `hace ${hours} horas`;
  const days = Math.round(hours / 24);
  if (days === 1) return 'ayer';
  if (days < 30) return `hace ${days} días`;
  return formatDateTime(value);
}

export function formatBytes(bytes?: number | null) {
  if (bytes == null || bytes <= 0) return '';
  const units = ['B', 'KB', 'MB', 'GB', 'TB'];
  let size = bytes;
  let unit = 0;
  while (size >= 1024 && unit < units.length - 1) {
    size /= 1024;
    unit += 1;
  }
  return `${size.toFixed(size >= 10 || unit === 0 ? 0 : 1)} ${units[unit]}`;
}

export function providerName(provider?: string) {
  return provider === 'supabase' ? 'Supabase' : 'PostgreSQL';
}
