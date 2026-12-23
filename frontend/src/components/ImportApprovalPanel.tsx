import { askConfirm, askText } from '../lib/dialog';
import { useEffect, useState } from 'react';
import { apiGet, apiPost } from '../lib/api';
import { formatDateTime } from '../lib/format';
import type { ImportOut, ImportRowResult } from '../lib/types';

/** Resultado de fila de una importación (`docs/04` §1.3). */
export const RESULT_LABELS: Record<string, string> = {
  pendiente: 'Pendiente',
  aprobada: 'Aprobada',
  rechazada: 'Rechazada',
  duplicada: 'Posible duplicado',
  error: 'Con error',
};

export const STATUS_LABELS: Record<string, string> = {
  procesando: 'Procesando',
  pendiente_aprobacion: 'Pendiente de aprobación',
  aprobada: 'Aprobada',
  rechazada: 'Rechazada',
  parcial: 'Parcial',
};

interface PendingImport extends ImportOut {
  submitted_by?: { id: number | null; email: string | null; full_name: string | null } | null;
}

function rowSummary(row: ImportRowResult): string {
  const raw = (row.raw ?? {}) as Record<string, string>;
  return [raw.legal_name, raw.country, raw.contact_name, raw.contact_email, raw.contact_whatsapp]
    .filter(Boolean).join(' · ') || '—';
}

function matchSummary(row: ImportRowResult): string {
  const detail = (row.detail ?? {}) as Record<string, unknown>;
  const matches = Array.isArray(detail.matches) ? (detail.matches as Record<string, unknown>[]) : [];
  const parts = matches.map((match) => (match.in_file_row ? `fila ${String(match.in_file_row)} del archivo` : `empresa #${String(match.company_id)}`));
  return parts.length ? `Coincide con ${parts.join(', ')}` : '';
}

function firstMatchCompany(row: ImportRowResult): number | null {
  const detail = (row.detail ?? {}) as Record<string, unknown>;
  const matches = Array.isArray(detail.matches) ? (detail.matches as Record<string, unknown>[]) : [];
  const match = matches.find((item) => typeof item.company_id === 'number');
  return match ? Number(match.company_id) : null;
}

/**
 * Bandeja de aprobación de importaciones del ejecutivo (`docs/03` §3.2.1,
 * `docs/12` DEC-05): revisión por fila y en lote. Aprobar crea las empresas
 * nuevas en la cartera del ejecutivo remitente y encola la invitación inicial
 * cuando es elegible; las filas duplicadas conservan la empresa existente.
 */
export default function ImportApprovalPanel({
  onDone,
  onClose,
  onOpenCompany,
}: {
  onDone: () => Promise<void>;
  onClose: () => void;
  onOpenCompany?: (companyId: number) => void;
}) {
  const [items, setItems] = useState<PendingImport[]>([]);
  const [current, setCurrent] = useState<ImportOut | null>(null);
  const [selectedRows, setSelectedRows] = useState<number[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function loadPending() {
    try {
      const payload = await apiGet<{ items: PendingImport[] }>('/v1/admin/imports/pending', { auth: true });
      setItems(payload.items);
    } catch {
      setError('No se pudo cargar la bandeja de importaciones.');
    }
  }

  useEffect(() => { void loadPending(); }, []);

  async function openImport(id: number) {
    setError(''); setSelectedRows([]);
    try {
      setCurrent(await apiGet<ImportOut>(`/v1/admin/imports/${id}`, { auth: true }));
    } catch {
      setError('No se pudo abrir la importación.');
    }
  }

  function toggleRow(rowId: number) {
    setSelectedRows((current) => (current.includes(rowId) ? current.filter((id) => id !== rowId) : [...current, rowId]));
  }

  async function decide(rows: number[], action: 'aprobar' | 'rechazar') {
    if (!current || rows.length === 0) return;
    let reason: string | undefined;
    if (action === 'rechazar') {
      reason = await askText('Motivo del rechazo (queda en el historial de la importación):') ?? undefined;
      if (reason === undefined) return;
    } else if (!await askConfirm(
      `¿Aprobar ${rows.length} fila(s)? Se crearán en la cartera del ejecutivo remitente y se encolará la invitación inicial cuando sea elegible.`,
    )) return;
    setBusy(true); setError('');
    try {
      const single = rows.length === 1;
      const path = single
        ? `/v1/admin/imports/${current.id}/rows/${rows[0]}/${action === 'aprobar' ? 'approve' : 'reject'}`
        : `/v1/admin/imports/${current.id}/${action === 'aprobar' ? 'approve' : 'reject'}-batch`;
      const body = single
        ? (action === 'rechazar' ? { reason } : undefined)
        : { row_ids: rows, reason };
      const result = await apiPost<{ import: ImportOut }>(path, body, { auth: true });
      setCurrent(result.import);
      setSelectedRows([]);
      await loadPending();
      await onDone();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : 'No se pudo revisar la fila.');
    } finally {
      setBusy(false);
    }
  }

  const rows = current?.rows ?? [];

  return <section>
    <div className="panel-toolbar">
      <h2>Importaciones pendientes de aprobación</h2>
      <button type="button" className="btn btn-secondary" onClick={onClose}>Cerrar</button>
    </div>
    <p className="panel-hint">
      Cargas presentadas por ejecutivos. Ninguna fila se incorpora a una cartera ni recibe invitación
      hasta que se aprueba aquí (`docs/03` §3.2.1).
    </p>
    {error && <p role="alert">{error}</p>}
    {current === null && <>
      <div className="panel-list">
        {items.map((item) => <article key={item.id}>
          <strong>{item.filename ?? `Importación #${item.id}`}</strong>
          <span>{item.submitted_by?.full_name ?? item.submitted_by?.email ?? 'Ejecutivo sin identificar'} · {STATUS_LABELS[item.status] ?? item.status}</span>
          <small>{item.created_at ? `Cargada el ${formatDateTime(item.created_at)} · ` : ''}{item.total} filas · {item.ok} válidas · {item.duplicates} posibles duplicados · {item.errors} con error</small>
          <div className="panel-steps-actions">
            <button type="button" className="btn btn-primary" disabled={busy} onClick={() => void openImport(item.id)}>Revisar filas</button>
          </div>
        </article>)}
        {items.length === 0 && <p>No hay importaciones pendientes de aprobación.</p>}
      </div>
    </>}
    {current !== null && <>
      <div className="panel-toolbar">
        <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => { setCurrent(null); void loadPending(); }}>Volver a la bandeja</button>
      </div>
      <p>
        <strong>{current.filename ?? `Importación #${current.id}`}</strong> · {STATUS_LABELS[current.status] ?? current.status} ·
        {' '}{current.created_at ? `cargada el ${formatDateTime(current.created_at)} · ` : ''}{current.total} filas · {current.ok} válidas · {current.duplicates} posibles duplicados · {current.errors} con error
        {current.reviewed_at ? ` · última revisión ${formatDateTime(current.reviewed_at)}` : ''}
      </p>
      <div className="panel-steps-actions">
        <button type="button" className="btn btn-primary" disabled={busy || selectedRows.length === 0} onClick={() => void decide(selectedRows, 'aprobar')}>Aprobar seleccionadas</button>
        <button type="button" className="btn is-danger" disabled={busy || selectedRows.length === 0} onClick={() => void decide(selectedRows, 'rechazar')}>Rechazar seleccionadas</button>
        <span>{selectedRows.length} seleccionadas</span>
      </div>
      <div className="panel-list">
        {rows.map((row) => {
          const companyId = firstMatchCompany(row);
          const pending = row.result === 'pendiente' || row.result === 'duplicada' || row.result === 'error';
          return <article key={row.id}>
            <label className="panel-check">
              <input type="checkbox" checked={selectedRows.includes(row.id)} disabled={!pending || busy} onChange={() => toggleRow(row.id)} />
              <strong>Fila {row.row_number}: {RESULT_LABELS[row.result] ?? row.result}</strong>
            </label>
            <span>{rowSummary(row)}</span>
            <small>
              {matchSummary(row)}
              {row.approved_at ? ` · aprobada ${formatDateTime(row.approved_at)}` : ''}
              {row.rejection_reason ? ` · rechazada: ${row.rejection_reason}` : ''}
            </small>
            <div className="panel-steps-actions">
              {pending && <>
                <button type="button" className="btn btn-primary" disabled={busy} onClick={() => void decide([row.id], 'aprobar')}>Aprobar</button>
                <button type="button" className="btn is-danger" disabled={busy} onClick={() => void decide([row.id], 'rechazar')}>Rechazar</button>
              </>}
              {companyId !== null && onOpenCompany && (
                <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => onOpenCompany(companyId)}>Abrir empresa</button>
              )}
            </div>
          </article>;
        })}
        {rows.length === 0 && <p>Esta importación no tiene filas.</p>}
      </div>
    </>}
  </section>;
}
