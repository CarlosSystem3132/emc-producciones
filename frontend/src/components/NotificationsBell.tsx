import { useCallback, useEffect, useState } from 'react';
import { apiGet, apiPost } from '../lib/api';
import { formatDateTime } from '../lib/format';
import type { NotificationItem, UserOut } from '../lib/types';

/** Texto visible de cada tipo de alerta (`docs/03` §2 y §4.5). */
const KIND_LABELS: Record<string, string> = {
  nuevo_lead_asignado: 'Nuevo lead asignado',
  stand_bloqueado: 'Stand bloqueado',
  bloqueo_por_expirar: 'Stand por expirar',
  bloqueo_expirado: 'Bloqueo expirado',
  reasignacion: 'Oportunidad reasignada',
  envio_fallido: 'Envío fallido',
  lead_sin_primer_contacto: 'Lead sin primer contacto',
  sin_actividad: 'Oportunidad sin actividad',
  alerta_sistema: 'Alerta del sistema',
  cuenta_envio_pausada: 'Cuenta de envío pausada',
  solicitud_empresa_existente: 'Solicitud de empresa ya registrada',
  asignacion_sin_candidatos: 'Asignación sin candidatos',
  reserva_sin_actividad: 'Reserva sin actividad',
};

export function notificationLabel(kind: string): string {
  return KIND_LABELS[kind] ?? kind;
}

/** Resumen del payload para la lista de la campana. */
function notificationDetail(item: NotificationItem): string {
  const payload = item.payload ?? {};
  const parts: string[] = [];
  for (const key of ['lead', 'stand', 'company_id', 'to', 'check', 'reason', 'email']) {
    const value = payload[key];
    if (value !== undefined && value !== null && value !== '') parts.push(`${key}: ${String(value)}`);
  }
  return parts.join(' · ');
}

interface Props {
  user: UserOut;
  onOpenTab?: (tab: string) => void;
}

/** Campana de notificaciones de la barra superior (`docs/03` §2). */
export default function NotificationsBell({ user, onOpenTab }: Props) {
  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [failed, setFailed] = useState(false);
  const prefix = user.role === 'admin' ? '/v1/admin' : '/v1/exec';

  const load = useCallback(async () => {
    try {
      const page = await apiGet<{ items: NotificationItem[] }>(`${prefix}/notifications`, {
        auth: true,
      });
      setItems(page.items ?? []);
      setFailed(false);
    } catch {
      setFailed(true);
    }
  }, [prefix]);

  useEffect(() => {
    void load();
    const timer = window.setInterval(() => void load(), 60_000);
    return () => window.clearInterval(timer);
  }, [load]);

  const unread = items.filter((item) => !item.read_at).length;

  async function markRead(item: NotificationItem) {
    if (item.read_at) return;
    try {
      const updated = await apiPost<NotificationItem>(
        `${prefix}/notifications/${item.id}/read`,
        undefined,
        { auth: true },
      );
      setItems((rows) => rows.map((row) => (row.id === updated.id ? updated : row)));
    } catch {
      // La campana nunca rompe el panel: se reintenta en la siguiente carga.
    }
  }

  return (
    <div className="panel-bell">
      <button
        type="button"
        className="panel-bell-toggle"
        aria-expanded={open}
        aria-label={unread ? `Notificaciones: ${unread} sin leer` : 'Notificaciones'}
        onClick={() => setOpen((value) => !value)}
      >
        <span aria-hidden="true">🔔</span>
        {unread > 0 && <span className="panel-bell-count">{unread > 99 ? '99+' : unread}</span>}
      </button>
      {open && (
        <div className="panel-bell-menu" role="dialog" aria-label="Notificaciones">
          <header>
            <strong>Notificaciones</strong>
            <button type="button" onClick={() => void load()}>Actualizar</button>
          </header>
          {failed && <p role="alert">No se pudieron cargar las notificaciones.</p>}
          {!failed && items.length === 0 && <p>No hay notificaciones.</p>}
          <ul>
            {[...items].reverse().slice(0, 15).map((item) => (
              <li key={item.id} className={item.read_at ? 'is-read' : 'is-unread'}>
                <button
                  type="button"
                  onClick={() => {
                    void markRead(item);
                    if (onOpenTab) onOpenTab(item.kind === 'alerta_sistema' ? 'envios' : 'inicio');
                    setOpen(false);
                  }}
                >
                  <strong>{notificationLabel(item.kind)}</strong>
                  <span>{notificationDetail(item)}</span>
                  <small>{item.sent_at ? formatDateTime(item.sent_at) : ''}</small>
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}
