/** Utilidades de formato compartidas por el sitio público y los paneles. */

/** Importe monetario (`$us 882`). */
export function formatMoney(
  amount: string | number | null | undefined,
  currency = '$us',
): string {
  if (amount === null || amount === undefined || amount === '') return '—';
  const n = typeof amount === 'string' ? Number.parseFloat(amount) : amount;
  if (Number.isNaN(n)) return String(amount);
  return `${currency} ${n.toLocaleString('es-BO', { maximumFractionDigits: 2 })}`;
}

/** Número simple (conteos, porcentajes). */
export function formatNumber(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === '') return '—';
  const n = typeof value === 'string' ? Number.parseFloat(value) : value;
  if (Number.isNaN(n)) return String(value);
  return n.toLocaleString('es-BO', { maximumFractionDigits: 2 });
}

/** Fecha corta (`21/4/2027`) en el idioma de la interfaz. */
export function formatDate(iso: string | null | undefined): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  return d.toLocaleDateString('es-BO');
}

/** Fecha y hora (`21/4/2027, 9:00`) en el idioma de la interfaz. */
export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  return d.toLocaleString('es-BO');
}

export interface Countdown {
  expired: boolean;
  text: string;
}

/** Cuenta regresiva tipo «29:58» o «01:12:45» para bloqueos temporales. */
export function countdownTo(target: string | null | undefined, nowMs: number = Date.now()): Countdown {
  if (!target) return { expired: true, text: '—' };
  const end = new Date(target).getTime();
  if (Number.isNaN(end)) return { expired: true, text: '—' };
  const diff = end - nowMs;
  if (diff <= 0) return { expired: true, text: '00:00' };
  const totalSeconds = Math.floor(diff / 1000);
  const hours = Math.floor(totalSeconds / 3600);
  const mins = Math.floor((totalSeconds % 3600) / 60);
  const secs = totalSeconds % 60;
  const pad = (n: number) => String(n).padStart(2, '0');
  return {
    expired: false,
    text: hours > 0 ? `${pad(hours)}:${pad(mins)}:${pad(secs)}` : `${pad(mins)}:${pad(secs)}`,
  };
}

/** Etiquetas en español para las etapas de seguimiento (`docs/03` §3.2). */
export const SEGUIMIENTO_LABELS: Record<string, string> = {
  sin_seguimiento: 'Sin seguimiento',
  invitada: 'Invitada',
  nuevo: 'Nuevo',
  contactado: 'Contactado',
  interesado: 'Interesado',
  propuesta_enviada: 'Propuesta enviada',
  negociacion: 'Negociación',
  reservado: 'Reservado',
  vendido: 'Vendido',
  descartado: 'Descartado',
};

export const SEGUIMIENTO_ORDER: string[] = [
  'sin_seguimiento',
  'invitada',
  'nuevo',
  'contactado',
  'interesado',
  'propuesta_enviada',
  'negociacion',
  'reservado',
  'vendido',
  'descartado',
];

/** Etiquetas de los estados del stand (`docs/03` §0). */
export const STAND_STATUS_LABELS: Record<string, string> = {
  disponible: 'Disponible',
  bloqueado_temporal: 'Bloqueado temporal',
  reservado: 'Reservado',
  vendido: 'Vendido',
};

/** Escapa un valor para un archivo CSV. */
function csvCell(value: unknown): string {
  const text = value === null || value === undefined ? '' : String(value);
  return /[",;\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

/** Genera el contenido CSV de una tabla (primera fila = encabezados). */
export function toCsv(rows: (string | number | null | undefined)[][]): string {
  const lines = rows.map((row) => row.map(csvCell).join(','));
  return `\uFEFF${lines.join('\r\n')}`;
}

/** Descarga un blob o texto como archivo. */
export function downloadBlob(filename: string, content: Blob | string, mime = 'text/plain'): void {
  const blob = typeof content === 'string' ? new Blob([content], { type: `${mime};charset=utf-8` }) : content;
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = filename;
  document.body.appendChild(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}
