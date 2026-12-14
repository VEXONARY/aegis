export const SCHEDULE_PRESETS = [
  { key: 'manual', title: 'Solo cuando yo lo pida', detail: 'Tú decides cuándo crear cada copia', value: '' },
  { key: 'daily', title: 'Todos los días', detail: 'De madrugada, a las 3:00', value: '0 3 * * *' },
  { key: 'twice', title: 'Dos veces al día', detail: 'A las 3:00 y a las 15:00', value: '0 3,15 * * *' },
  { key: 'weekly', title: 'Una vez por semana', detail: 'Los domingos a las 3:00', value: '0 3 * * 0' },
  { key: 'monthly', title: 'Una vez al mes', detail: 'El día 1 a las 3:00', value: '0 3 1 * *' },
] as const;

const DAYS = ['domingo', 'lunes', 'martes', 'miércoles', 'jueves', 'viernes', 'sábado'];

function time(hour: string, minute: string) {
  return `${hour.padStart(2, '0')}:${minute.padStart(2, '0')}`;
}

/** Describe un horario en palabras. Devuelve null si no se puede describir de forma simple. */
export function describeSchedule(value?: string | null): string {
  const cron = (value ?? '').trim();
  if (!cron) return 'Solo cuando tú lo pidas';
  const preset = SCHEDULE_PRESETS.find((option) => option.value === cron);
  if (preset) return `${preset.title}, ${preset.detail.charAt(0).toLowerCase()}${preset.detail.slice(1)}`;
  const parts = cron.split(/\s+/);
  if (parts.length === 5) {
    const [minute, hour, dayOfMonth, month, dayOfWeek] = parts;
    const simple = /^\d+$/;
    if (simple.test(minute) && simple.test(hour) && month === '*') {
      if (dayOfMonth === '*' && dayOfWeek === '*') return `Todos los días a las ${time(hour, minute)}`;
      if (dayOfMonth === '*' && simple.test(dayOfWeek)) return `Cada ${DAYS[Number(dayOfWeek) % 7]} a las ${time(hour, minute)}`;
      if (simple.test(dayOfMonth) && dayOfWeek === '*') return `El día ${dayOfMonth} de cada mes a las ${time(hour, minute)}`;
    }
  }
  return 'Horario personalizado';
}
