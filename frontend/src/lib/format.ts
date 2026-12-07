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

export function formatDate(iso: string | null | undefined): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  return d.toLocaleDateString('es-BO', { day: '2-digit', month: '2-digit', year: 'numeric' });
}

export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  return d.toLocaleString('es-BO', {
    day: '2-digit',
    month: '2-digit',
    year: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

/** Tiempo transcurrido relativo («hace 3 h»). */
export function timeAgo(iso: string | null | undefined): string {
  if (!iso) return '—';
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return String(iso);
  const diffMs = Date.now() - d.getTime();
  const mins = Math.floor(diffMs / 60000);
  if (mins < 1) return 'ahora';
  if (mins < 60) return `hace ${mins} min`;
  const hours = Math.floor(mins / 60);
  if (hours < 24) return `hace ${hours} h`;
  const days = Math.floor(hours / 24);
  return `hace ${days} d`;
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

/** Nombre visible de un stand (código). */
export function standLabel(code: string | null | undefined, id?: number): string {
  return code || (id !== undefined ? `#${id}` : '—');
}

/** Escapa un valor para un archivo CSV. */
function csvCell(value: unknown): string {
  const text = value === null || value === undefined ? '' : String(value);
  return /[",;\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

/** Genera el contenido CSV de una tabla. */
export function toCsv(
  columns: { key: string; label: string }[],
  rows: Record<string, unknown>[],
): string {
  const lines = [columns.map((c) => csvCell(c.label)).join(',')];
  for (const row of rows) {
    lines.push(columns.map((c) => csvCell(row[c.key])).join(','));
  }
  return `\uFEFF${lines.join('\n')}`;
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
