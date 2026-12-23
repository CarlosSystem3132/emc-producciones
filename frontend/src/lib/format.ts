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

/** Etiquetas de la dimensión **Venta** (estado del proceso comercial). */
export const SALE_STATE_LABELS: Record<string, string> = {
  en_prospeccion: 'En prospección',
  reservado: 'Reservado',
  en_negociacion: 'En negociación',
  vendido: 'Vendido',
  descartado: 'Descartado',
};

/** Etiquetas de la dimensión **Informativo** (tipos de documento alcanzados). */
export const INFORMATIVE_LABELS: Record<string, string> = {
  invitacion: 'Invitación',
  constancia: 'Constancia',
  nutricion: 'Nutrición',
  invitacion_comercial: 'Invitación comercial',
  propuesta: 'Propuesta',
  contrato: 'Contrato',
};

/** Orden de los badges informativos. */
export const INFORMATIVE_ORDER: string[] = [
  'invitacion',
  'constancia',
  'nutricion',
  'invitacion_comercial',
  'propuesta',
  'contrato',
];

/** Clase CSS para colorear el estado de venta. */
export function saleStateClass(state: string | null | undefined): string {
  if (state === 'vendido') return 'pill pill-green';
  if (state === 'en_negociacion') return 'pill pill-blue';
  if (state === 'reservado') return 'pill pill-amber';
  if (state === 'descartado') return 'pill pill-gray';
  return 'pill pill-gray';
}

/** Etiquetas de los estados del stand (`docs/03` §0). */
export const STAND_STATUS_LABELS: Record<string, string> = {
  disponible: 'Disponible',
  bloqueado_temporal: 'Bloqueado temporal',
  reservado: 'Reservado',
  vendido: 'Vendido',
};

/**
 * Estado en lenguaje claro para el personal no técnico.
 * Un bloqueo temporal se muestra como «Reservado (bloqueado 30 min)» con su
 * cuenta regresiva (`docs/03` §0).
 */
export function standDisplayStatus(
  status: string | null | undefined,
  holdExpiresAt?: string | null,
  now: number = Date.now(),
): string {
  if (status === 'bloqueado_temporal') {
    const restante = holdRemainingText(holdExpiresAt, now);
    return restante ? `Reservado (bloqueado ${restante})` : 'Reservado (bloqueo expirado)';
  }
  if (status === 'reservado') return 'Reservado';
  if (status === 'vendido') return 'Vendido';
  return 'Disponible';
}

/** Tiempo restante de un bloqueo en minutos, o cadena vacía si ya venció. */
export function holdRemainingText(holdExpiresAt?: string | null, now: number = Date.now()): string {
  if (!holdExpiresAt) return '';
  const end = new Date(holdExpiresAt).getTime();
  const diff = end - now;
  if (!Number.isFinite(diff) || diff <= 0) return '';
  const mins = Math.ceil(diff / 60000);
  return `${mins} min`;
}

/** Clase CSS para colorear el estado (verde/ámbar/azul/gris). */
export function standStatusClass(status: string | null | undefined): string {
  if (status === 'disponible') return 'pill pill-green';
  if (status === 'bloqueado_temporal') return 'pill pill-amber';
  if (status === 'reservado') return 'pill pill-blue';
  return 'pill pill-gray';
}

/** Estados de la reserva (`docs/04` §1.3 y §7.5): los seis estados del modelo. */
export const RESERVATION_STATUS_LABELS: Record<string, string> = {
  bloqueo_temporal: 'Bloqueo temporal',
  en_negociacion: 'En negociación',
  reservado: 'Reservado (confirmado)',
  vendido: 'Vendido',
  expirada: 'Expirada',
  cancelada: 'Cancelada',
};

/** Estado de la reserva en texto claro (`docs/03` §0: los paneles muestran todos). */
export function reservationStatusLabel(status: string | null | undefined): string {
  return (status && RESERVATION_STATUS_LABELS[status]) || status || '—';
}

/** Etapas de la oportunidad (`docs/04` §1.3): catálogo único de formularios. */
export const LEAD_STAGE_OPTIONS: { value: string; label: string }[] = [
  { value: 'nuevo', label: 'Nuevo' },
  { value: 'contactado', label: 'Contactado' },
  { value: 'interesado', label: 'Interesado' },
  { value: 'propuesta_enviada', label: 'Propuesta enviada' },
  { value: 'negociacion', label: 'Negociación' },
  { value: 'reservado', label: 'Reservado' },
  { value: 'vendido', label: 'Vendido' },
  { value: 'descartado', label: 'Descartado' },
];

/** Etapas admitidas al liberar o cancelar: sin `reservado` ni `vendido`. */
export const LEAD_STAGE_RELEASE_OPTIONS: { value: string; label: string }[] = LEAD_STAGE_OPTIONS.filter(
  ({ value }) => value !== 'reservado' && value !== 'vendido',
);

/** Tipos de actividad (`docs/04` §1.3); `sistema` lo registra la API, no el usuario. */
export const ACTIVITY_TYPE_LABELS: Record<string, string> = {
  llamada: 'Llamada',
  whatsapp: 'WhatsApp',
  correo: 'Correo',
  reunion: 'Reunión',
  nota: 'Nota',
  sistema: 'Sistema',
};

/** Tipos de actividad que el usuario puede registrar en un formulario. */
export const ACTIVITY_TYPE_OPTIONS: { value: string; label: string }[] = Object.entries(
  ACTIVITY_TYPE_LABELS,
)
  .filter(([value]) => value !== 'sistema')
  .map(([value, label]) => ({ value, label }));

/** Etiquetas de los tipos de envío (correos) para el panel. */
export const OUTBOUND_KIND_LABELS: Record<string, string> = {
  invitacion: 'Invitación por correo (texto plano)',
  constancia: 'Constancia de reserva',
  documento: 'Documento (propuesta / contrato)',
  nutricion: 'Correo de seguimiento (N1)',
  interno: 'Aviso interno al ejecutivo',
};

/** Etiquetas del estado de un envío. */
export const OUTBOUND_STATUS_LABELS: Record<string, string> = {
  en_cola: 'En espera de envío',
  enviado: 'Enviado',
  error: 'Error al enviar',
  pausado: 'Pausado',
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

export function downloadCsv(filename: string, rows: Parameters<typeof toCsv>[0]): void {
  downloadBlob(filename, toCsv(rows), 'text/csv');
}
export function standPrice(stand: { area_m2: number | string; price_per_m2: number | string }): number {
  return Number(stand.area_m2) * Number(stand.price_per_m2);
}
