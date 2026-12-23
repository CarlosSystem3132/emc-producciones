import { askConfirm, askText } from '../lib/dialog';
import { useEffect, useState } from 'react';
import { apiPost, fetchAllPages } from '../lib/api';
import type { Company, DuplicateCandidate } from '../lib/types';

const ACTIONS = [
  ['vincular', 'Vincular al existente'],
  ['distinto', 'Mantener distintas'],
  ['fusionar', 'Fusionar'],
  ['revision', 'Dejar en revisión'],
] as const;

/** Señales de duplicado (`docs/04` §2) en lenguaje claro. */
const SIGNAL_LABELS: Record<string, string> = {
  nombre_normalizado: 'Razón social idéntica',
  nombre_similar: 'Razón social similar',
  correo: 'Correo en común',
  telefono: 'Teléfono o WhatsApp en común',
  nit: 'NIT en común',
};

function signalsSummary(raw: unknown): string {
  const list = Array.isArray(raw) ? raw : [];
  const parts = list.map((item) => {
    const entry = (item ?? {}) as Record<string, unknown>;
    const [kind, value] = Object.entries(entry)[0] ?? [];
    const label = SIGNAL_LABELS[kind ?? ''] ?? String(kind ?? 'Señal');
    if (kind === 'nombre_similar') return `${label} (${Math.round(Number(value) * 100)} %)`;
    return value === undefined || value === null || value === '' ? label : `${label}: ${String(value)}`;
  });
  return parts.length ? parts.join(' · ') : 'Sin señales detalladas.';
}

/** Comparación lado a lado de las dos empresas del par (`docs/03` §3.2). */
function CompanyCard({ company, fallbackId }: { company: Company | undefined; fallbackId: number }) {
  if (!company) return <dl><dt>Empresa</dt><dd>Empresa #{fallbackId} (no disponible)</dd></dl>;
  return (
    <dl>
      <dt>Razón social</dt><dd>{company.legal_name}</dd>
      <dt>NIT</dt><dd>{company.tax_id ?? '—'}</dd>
      <dt>País</dt><dd>{company.country}{company.city ? ` · ${company.city}` : ''}</dd>
      <dt>Departamento</dt><dd>{company.department ?? '—'}</dd>
      <dt>Sitio web</dt><dd>{company.website ?? '—'}</dd>
      <dt>Origen</dt><dd>{company.origin ?? '—'}</dd>
      <dt>Contacto</dt><dd>{company.contact_status === 'con_contacto' ? 'Con contacto' : 'Sin contacto'}</dd>
    </dl>
  );
}

/**
 * Cola de duplicados (`docs/03` §3.2): comparación lado a lado con «Vincular al
 * existente», «Mantener como distintas», «Fusionar» (confirma) y «Dejar en revisión».
 */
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
    if (action === 'fusionar' && !await askConfirm('¿Fusionar los datos de ambas empresas? Esta acción mueve contactos y oportunidades y no elimina el registro fusionado.')) return;
    if (action === 'revision') reason = await askText('Motivo para dejarlo en revisión:') ?? undefined;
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
      <small>Coincidencia: {Number(row.score).toLocaleString('es-BO', { style: 'percent', maximumFractionDigits: 1 })} · {signalsSummary(row.signals)}</small>
      <div className="panel-board">
        <section className="panel-board-col">
          <h2>Empresa registrada</h2>
          <CompanyCard company={companies.find((company) => company.id === row.company_a)} fallbackId={row.company_a} />
        </section>
        <section className="panel-board-col">
          <h2>Posible duplicado</h2>
          <CompanyCard company={companies.find((company) => company.id === row.company_b)} fallbackId={row.company_b} />
        </section>
      </div>
      <div className="panel-steps-actions">{ACTIONS.map(([action, label]) => <button key={action} className="btn btn-secondary" disabled={busy} onClick={() => void resolve(row.id, action)}>{label}</button>)}</div>
    </article>)}{rows.length === 0 && <p>No hay duplicados pendientes.</p>}</div>
  </section>;
}
