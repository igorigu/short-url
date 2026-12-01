export function parseApiDate(value: string | null | undefined): Date | null {
  const m = value?.match(/^(\d{2})-(\d{2})-(\d{4}) (\d{2}):(\d{2}):(\d{2})$/);
  if (!m) {
    return null;
  }
  const [, d, mo, y, h, mi, s] = m;
  return new Date(`${y}-${mo}-${d}T${h}:${mi}:${s}-03:00`);
}

export function formatApiDate(value: string | null | undefined): string {
  const m = value?.match(/^(\d{2})-(\d{2})-(\d{4}) (\d{2}):(\d{2})/);
  return m ? `${m[1]}/${m[2]}/${m[3]} às ${m[4]}:${m[5]}` : (value ?? '');
}

const rtf = new Intl.RelativeTimeFormat('pt-BR', { numeric: 'auto' });
const UNITS: [Intl.RelativeTimeFormatUnit, number][] = [
  ['year', 365 * 24 * 3600],
  ['month', 30 * 24 * 3600],
  ['day', 24 * 3600],
  ['hour', 3600],
  ['minute', 60],
];

export function relativeTime(date: Date | null, now = Date.now()): string {
  if (!date) {
    return '';
  }
  const seconds = Math.round((date.getTime() - now) / 1000);
  for (const [unit, size] of UNITS) {
    if (Math.abs(seconds) >= size) {
      return rtf.format(Math.round(seconds / size), unit);
    }
  }
  return seconds >= 0 ? 'em instantes' : 'agora mesmo';
}

const WEEKDAYS = ['dom', 'seg', 'ter', 'qua', 'qui', 'sex', 'sáb'];

export function formatDay(isoDay: string): string {
  const [y, m, d] = isoDay.split('-').map(Number);
  const weekday = WEEKDAYS[new Date(Date.UTC(y, m - 1, d)).getUTCDay()];
  return `${String(d).padStart(2, '0')}/${String(m).padStart(2, '0')} (${weekday})`;
}
