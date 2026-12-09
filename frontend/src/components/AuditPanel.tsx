import { useEffect, useState } from 'react';
import { apiGet } from '../lib/api';
import { formatDateTime } from '../lib/format';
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
];

export default function AuditPanel() {
  const [entries, setEntries] = useState<AuditEntry[]>([]);
  const [action, setAction] = useState('');
  const [entity, setEntity] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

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
    const quote = (value: unknown) => `"${String(value ?? '').replaceAll('"', '""')}"`;
    const header = ['fecha', 'usuario', 'accion', 'entidad', 'entidad_id', 'detalle', 'ip'];
    const body = rows.map((entry) => [
      entry.created_at,
      entry.actor_user_id ?? 'sistema',
      entry.action,
      entry.entity,
      entry.entity_id ?? '',
      JSON.stringify(entry.diff ?? {}),
      entry.ip ?? '',
    ]);
    const csv = [header, ...body].map((row) => row.map(quote).join(',')).join('\r\n');
    const url = URL.createObjectURL(new Blob([`\uFEFF${csv}`], { type: 'text/csv;charset=utf-8' }));
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = 'auditoria-emc.csv';
    anchor.click();
    URL.revokeObjectURL(url);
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
                {entry.actor_kind === 'sistema' ? 'Sistema' : `Usuario ${entry.actor_user_id ?? '—'}`}
              </span>
              {entry.diff && <small className="panel-row-code">{JSON.stringify(entry.diff)}</small>}
            </div>
          </li>
        ))}
      </ul>
      {!busy && rows.length === 0 && <p>Sin registros para los filtros elegidos.</p>}
    </section>
  );
}
