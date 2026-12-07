import { useEffect, useState } from 'react';
import { apiPost, fetchAllPages } from '../lib/api';
import type { Company, DuplicateCandidate } from '../lib/types';

const ACTIONS = [
  ['vincular', 'Vincular al existente'],
  ['distinto', 'Mantener distintas'],
  ['fusionar', 'Fusionar'],
  ['revision', 'Dejar en revisión'],
] as const;

export default function DuplicatesPanel({ companies, onDone }: { companies: Company[]; onDone: () => Promise<void> }) {
  const [rows, setRows] = useState<DuplicateCandidate[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  async function load() {
    try { setRows(await fetchAllPages<DuplicateCandidate>('/v1/admin/duplicates?status=pendiente', { auth: true })); }
    catch { setError('No se pudo cargar la cola de duplicados.'); }
  }
  useEffect(() => { void load(); }, []);
  async function resolve(id: number, action: string) {
    let reason: string | undefined;
    if (action === 'fusionar' && !window.confirm('¿Fusionar los datos de ambas empresas? Esta acción mueve contactos y oportunidades y no elimina el registro fusionado.')) return;
    if (action === 'revision') reason = window.prompt('Motivo para dejarlo en revisión:') ?? undefined;
    setBusy(true); setError('');
    try {
      await apiPost(`/v1/admin/duplicates/${id}/resolve`, { action, reason }, { auth: true });
      await load(); await onDone();
    } catch { setError('No se pudo resolver el posible duplicado.'); }
    finally { setBusy(false); }
  }
  const name = (id: number) => companies.find((company) => company.id === id)?.legal_name ?? `Empresa #${id}`;
  return <section>
    <h1>Duplicados pendientes</h1>
    {error && <p role="alert">{error}</p>}
    <div className="panel-list">{rows.map((row) => <article key={row.id}>
      <strong>{name(row.company_a)} ↔ {name(row.company_b)}</strong>
      <small>Coincidencia: {Number(row.score).toLocaleString('es-BO', { style: 'percent', maximumFractionDigits: 1 })} · Señales: {JSON.stringify(row.signals ?? {})}</small>
      <div className="panel-steps-actions">{ACTIONS.map(([action, label]) => <button key={action} className="btn btn-secondary" disabled={busy} onClick={() => void resolve(row.id, action)}>{label}</button>)}</div>
    </article>)}{rows.length === 0 && <p>No hay duplicados pendientes.</p>}</div>
  </section>;
}
