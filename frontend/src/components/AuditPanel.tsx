import { useEffect, useState } from 'react';
import { apiGet } from '../lib/api';
import { downloadBlob, formatDateTime, toCsv } from '../lib/format';
import type { AuditEntry } from '../lib/types';

/** Auditoría del administrador (`docs/03` §3.13): solo lectura, con filtros y exportación. */

const ACTIONS = [
  { id: '', label: 'Todas las acciones' },
  { id: 'stand_bloqueado', label: 'Stand bloqueado' },
  { id: 'stand_reservado', label: 'Stand reservado' },
  { id: 'stand_vendido', label: 'Stand vendido' },
  { id: 'stand_disponible', label: 'Stand liberado' },
  { id: 'lead_creado', label: 'Lead creado' },
  { id: 'lead_asignado', label: 'Lead asignado' },
  { id: 'lead_etapa', label: 'Cambio de etapa' },
  { id: 'documento_generado', label: 'Documento generado' },
  { id: 'documento_enviado', label: 'Documento enviado' },
  { id: 'envio_fallido', label: 'Envío fallido' },
  { id: 'ajuste_actualizado', label: 'Ajuste actualizado' },
  { id: 'sender_account_paused', label: 'Cuenta de envío pausada' },
  { id: 'venta_directa_registrada', label: 'Venta directa' },
  { id: 'venta_registrada', label: 'Venta registrada' },
  { id: 'contacto_creado', label: 'Contacto creado' },
  { id: 'contacto_editado', label: 'Contacto editado' },
  { id: 'empresa_reasignada', label: 'Empresa reasignada' },
  { id: 'empresa_editada', label: 'Empresa editada' },
];

export default function AuditPanel() {
  const [entries, setEntries] = useState<AuditEntry[]>([]);
  /** Nombres de usuario por id: la auditoría nunca muestra números (`docs/03`). */
  const [userNames, setUserNames] = useState<Record<number, string>>({});
  const [action, setAction] = useState('');
  const [entity, setEntity] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    apiGet<{ items: { id: number; full_name: string; email: string }[] }>('/v1/admin/users', { auth: true })
      .then((page) => setUserNames(Object.fromEntries((page.items ?? []).map((row) => [row.id, row.full_name]))))
      .catch(() => setUserNames({}));
  }, []);

  /** Detalle en lenguaje claro (`docs/03` §0.6). */
  const diffSummary = (diff: Record<string, unknown> | null | undefined): string =>
    Object.entries(diff ?? {})
      .map(([key, value]) => `${key.replaceAll('_', ' ')}: ${String(value)}`)
      .join(' · ');

  const actorLabel = (entry: AuditEntry): string => {
    if (entry.actor_kind === 'sistema') return 'Sistema';
    return entry.actor_user_id !== null && entry.actor_user_id !== undefined
      ? userNames[entry.actor_user_id] ?? `Usuario ${entry.actor_user_id}`
      : '—';
  };

  useEffect(() => {
    let cancelled = false;
    async function load() {
      setBusy(true);
      setError('');
      try {
        const params = new URLSearchParams();
        if (entity.trim()) params.set('entity', entity.trim());
        const page = await apiGet<{ items: AuditEntry[] }>(
          `/v1/admin/audit?${params.toString()}`,
          { auth: true },
        );
        if (!cancelled) setEntries(page.items ?? []);
      } catch {
        if (!cancelled) setError('No se pudo cargar la auditoría.');
      } finally {
        if (!cancelled) setBusy(false);
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, [entity]);

  const rows = action ? entries.filter((entry) => entry.action === action) : entries;

  function exportCsv() {
    const header = ['fecha', 'usuario', 'accion', 'entidad', 'entidad_id', 'detalle', 'ip'];
    const body = rows.map((entry) => [
      entry.created_at,
      actorLabel(entry),
      entry.action,
      entry.entity,
      entry.entity_id ?? '',
      JSON.stringify(entry.diff ?? {}),
      entry.ip ?? '',
    ]);
    downloadBlob('auditoria-emc.csv', toCsv([header, ...body]));
  }

  return (
    <section>
      <h1>Auditoría</h1>
      {error && <p role="alert">{error}</p>}
      <div className="panel-toolbar">
        <label>Entidad
          <input value={entity} onChange={(e) => setEntity(e.target.value)} placeholder="stand, lead, document…" />
        </label>
        <label>Acción
          <select value={action} onChange={(e) => setAction(e.target.value)}>
            {ACTIONS.map((item) => (
              <option key={item.id} value={item.id}>{item.label}</option>
            ))}
          </select>
        </label>
        <button type="button" className="btn btn-secondary" onClick={exportCsv}>Exportar</button>
      </div>
      {busy && <p role="status">Cargando…</p>}
      <ul className="panel-list">
        {rows.map((entry) => (
          <li key={entry.id} className="panel-list-row">
            <div className="panel-row-main">
              <strong>{entry.action} · {entry.entity} {entry.entity_id ?? ''}</strong>
              <span>
                {entry.created_at ? formatDateTime(entry.created_at) : ''} ·{' '}
                {actorLabel(entry)}
              </span>
              {entry.diff && <small className="panel-row-code">{diffSummary(entry.diff)}</small>}
            </div>
          </li>
        ))}
      </ul>
      {!busy && rows.length === 0 && <p>Sin registros para los filtros elegidos.</p>}
    </section>
  );
}
