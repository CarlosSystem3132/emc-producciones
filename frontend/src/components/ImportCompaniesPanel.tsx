import { useState, useEffect } from 'react';
import { apiDownload, apiGet, apiPost, apiPrefix, ApiError } from '../lib/api';
import { downloadBlob, formatDateTime, toCsv } from '../lib/format';
import type { ExecutiveOut, ImportOut, UserOut } from '../lib/types';
import { RESULT_LABELS, STATUS_LABELS } from './ImportApprovalPanel';

const HEADERS = ['legal_name', 'rubro', 'contact_name', 'contact_position', 'contact_email', 'contact_whatsapp', 'contact_phone', 'city', 'country'];

function parseCsv(text: string): { headers: string[]; rows: string[][] } {
  const rows: string[][] = [];
  let row: string[] = [], cell = '', quoted = false;
  for (let i = 0; i < text.length; i += 1) {
    const char = text[i];
    if (char === '"' && quoted && text[i + 1] === '"') { cell += '"'; i += 1; }
    else if (char === '"') quoted = !quoted;
    else if (char === ',' && !quoted) { row.push(cell); cell = ''; }
    else if ((char === '\n' || char === '\r') && !quoted) {
      if (char === '\r' && text[i + 1] === '\n') i += 1;
      row.push(cell); cell = '';
      if (row.some((value) => value.trim())) rows.push(row);
      row = [];
    } else cell += char;
  }
  if (cell || row.length) { row.push(cell); rows.push(row); }
  if (rows.length < 2) throw new Error('El archivo debe incluir encabezados y al menos una fila.');
  const headers = rows.shift()!.map((header) => header.trim().replace(/^\uFEFF/, ''));
  return { headers, rows: rows.map((values) => headers.map((_, index) => (values[index] ?? '').trim())) };
}

/** Detalle de fila en lenguaje claro (sin JSON crudo, `docs/03` §0.6). */
function detailSummary(detail: unknown): string {
  const record = (detail ?? {}) as Record<string, unknown>;
  const parts: string[] = [];
  for (const [key, value] of Object.entries(record)) {
    if (value === null || value === undefined || value === '') continue;
    if (key === 'matches' && Array.isArray(value)) {
      const matches = value.map((item) => {
        const entry = (item ?? {}) as Record<string, unknown>;
        return entry.in_file_row ? `fila ${String(entry.in_file_row)} del archivo` : `empresa #${String(entry.company_id)}`;
      });
      if (matches.length) parts.push(`Posible duplicado de ${matches.join(', ')}`);
      continue;
    }
    parts.push(`${key.replaceAll('_', ' ')}: ${String(value)}`);
  }
  return parts.join(' · ');
}

/**
 * Importar empresas (`docs/03` §3.2, `docs/06` AF-08): plantilla CSV, carga
 * CSV de encabezados fijos (5 MB), asignación, vista previa con válidas /
 * duplicadas / errores y confirmación.
 */
export default function ImportCompaniesPanel({ user, executives, onDone }: { user: UserOut; executives: ExecutiveOut[]; onDone: () => Promise<void> }) {
  const [preview, setPreview] = useState<ImportOut | null>(null);
  const [submitted, setSubmitted] = useState<ImportOut | null>(null);
  /** «Mis importaciones» (`docs/03` §4.2): estado y filas del ejecutivo. */
  const [myImports, setMyImports] = useState<ImportOut[]>([]);
  const [openImport, setOpenImport] = useState<ImportOut | null>(null);
  const [owner, setOwner] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const prefix = apiPrefix(user);

  async function loadMyImports() {
    if (user.role !== 'ejecutivo') return;
    try {
      const page = await apiGet<{ items: ImportOut[] }>('/v1/exec/imports', { auth: true });
      setMyImports(page.items ?? []);
    } catch {
      setMyImports([]);
    }
  }

  async function openImportRows(item: ImportOut) {
    if (openImport?.id === item.id) { setOpenImport(null); return; }
    try {
      setOpenImport(await apiGet<ImportOut>(`/v1/exec/imports/${item.id}`, { auth: true }));
    } catch {
      setError('No se pudo abrir la importación.');
    }
  }

  useEffect(() => { void loadMyImports(); }, []);

  async function sendPreview(rows: Record<string, string>[], filename: string) {
    const result = await apiPost<ImportOut>(`${prefix}/imports`, { filename, rows }, { auth: true });
    setPreview(result);
  }

  async function loadFile(file?: File) {
    if (!file) return;
    setError(''); setPreview(null);
    if (file.size > 5 * 1024 * 1024) { setError('El archivo supera el máximo de 5 MB.'); return; }
    if (!file.name.toLowerCase().endsWith('.csv')) { setError('La importación acepta únicamente archivos CSV con la plantilla descargada.'); return; }
    setBusy(true);
    try {
      const { headers, rows } = parseCsv(await file.text());
      if (JSON.stringify(headers) !== JSON.stringify(HEADERS)) {
        setError('Los encabezados no coinciden con la plantilla fija. Descarga la plantilla CSV y vuelve a intentarlo.');
        return;
      }
      await sendPreview(rows.map((row) => Object.fromEntries(headers.map((header, index) => [header, row[index] ?? '']))), file.name);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : reason instanceof Error ? reason.message : 'No se pudo revisar el archivo.');
    } finally { setBusy(false); }
  }

  async function downloadTemplate() {
    if (user.role === 'admin') {
      try {
        const { blob, filename } = await apiDownload('/v1/admin/imports/template', { auth: true });
        const link = document.createElement('a'); link.href = URL.createObjectURL(blob); link.download = filename ?? 'plantilla-empresas.csv'; link.click(); URL.revokeObjectURL(link.href);
        return;
      } catch { /* usa la plantilla local compatible */ }
    }
    downloadBlob('plantilla-empresas.csv', `${HEADERS.join(',')}\n`, 'text/csv');
  }

  async function confirmImport() {
    if (!preview) return;
    setBusy(true); setError('');
    try {
      if (user.role === 'admin') {
        // `docs/03` §3.2 paso 2 y DEC-11: equitativo, ejecutivo específico o sin asignar.
        const specific = owner && owner !== 'sin_asignar';
        await apiPost(`/v1/admin/imports/${preview.id}/confirm`, {
          assignment_mode: owner === 'sin_asignar' ? 'sin_asignar' : specific ? 'ejecutivo_especifico' : 'equitativa',
          owner_executive_id: specific ? Number(owner) : null,
        }, { auth: true });
        setPreview(null); await onDone();
      } else {
        // `docs/05` §2.2 y DEC-05: la carga del ejecutivo queda `pendiente_aprobacion`;
        // no se crean empresas definitivas ni se envía correo hasta la aprobación.
        setSubmitted(await apiPost<ImportOut>(`/v1/exec/imports/${preview.id}/submit`, undefined, { auth: true }));
        setPreview(null); await onDone(); await loadMyImports();
      }
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'No se pudo confirmar la importación.'); }
    finally { setBusy(false); }
  }

  const rows = preview?.rows ?? [];
  return <section>
    <h2>Importar empresas</h2>
    <p>Descarga la plantilla fija, completa sus columnas y sube un archivo <strong>CSV</strong> de hasta 5 MB. Después {user.role === 'admin' ? 'elige a quién asignar,' : ''} revisa la vista previa y {user.role === 'admin' ? 'confirma' : 'envíala a la aprobación del administrador'}.</p>
    {error && <p role="alert">{error}</p>}
    {submitted && (
      <p role="status">Importación enviada a la aprobación del administrador. Estado: <strong>{submitted.status}</strong>. No se crean empresas en tu cartera ni se envían invitaciones hasta que el administrador apruebe cada fila.</p>
    )}
    <div className="panel-toolbar">
      <button className="btn btn-secondary" type="button" onClick={downloadTemplate}>Descargar plantilla CSV</button>
      <label className="btn btn-primary">Elegir archivo CSV<input type="file" accept=".csv,text/csv" hidden disabled={busy} onChange={(event) => void loadFile(event.currentTarget.files?.[0])} /></label>
      {user.role === 'admin' && <label>Asignar a<select value={owner} onChange={(event) => setOwner(event.target.value)}><option value="">Equitativamente</option><option value="sin_asignar">Dejar sin asignar</option>{executives.filter((item) => item.status === 'activo').map((item) => <option key={item.id} value={item.id}>{item.profile?.display_name ?? item.full_name}</option>)}</select></label>}
    </div>
    {busy && <p role="status">Procesando…</p>}
    {preview && <>
      <p role="status">Vista previa: {preview.total} filas · {preview.ok} válidas · {preview.duplicates} posibles duplicados · {preview.errors} con error.</p>
      {rows.length > 0 && <div className="panel-list">{rows.map((item) => <article key={item.row_number}><strong>Fila {item.row_number}: {item.result}</strong><small>{detailSummary(item.detail)}</small></article>)}</div>}
      {preview.errors > 0 && <button className="btn btn-secondary" type="button" onClick={() => downloadBlob('errores-importacion.csv', toCsv([
        ['fila', 'resultado', 'detalle'],
        ...rows.filter((item) => item.result === 'error').map((item) => [item.row_number, item.result, detailSummary(item.detail)]),
      ]), 'text/csv')}>Descargar errores</button>}
      <button className="btn btn-primary" type="button" disabled={busy || preview.ok + preview.duplicates === 0} onClick={() => void confirmImport()}>{user.role === 'admin' ? `Confirmar ${preview.ok + preview.duplicates} empresas` : 'Enviar a aprobación del administrador'}</button>
    </>}
    {/* «Mis importaciones» (`docs/03` §4.2): estado y motivos por fila. */}
    {user.role === 'ejecutivo' && <>
      <h3>Mis importaciones</h3>
      <p className="panel-hint">Estado de las cargas presentadas al administrador y motivo de cada fila rechazada.</p>
      <div className="panel-list">
        {myImports.map((item) => (
          <article key={item.id}>
            <strong>{item.filename ?? `Importación #${item.id}`}</strong>
            <span>{STATUS_LABELS[item.status] ?? item.status}</span>
            <small>{item.created_at ? `Cargada el ${formatDateTime(item.created_at)} · ` : ''}{item.total} filas · {item.ok} válidas · {item.duplicates} posibles duplicados · {item.errors} con error{item.reviewed_at ? ` · revisada ${formatDateTime(item.reviewed_at)}` : ''}</small>
            <div className="panel-steps-actions">
              <button type="button" className="btn btn-secondary" onClick={() => void openImportRows(item)}>
                {openImport?.id === item.id ? 'Ocultar filas' : 'Ver filas'}
              </button>
            </div>
            {openImport?.id === item.id && <div className="panel-list">
              {(openImport.rows ?? []).map((row) => (
                <article key={row.id}>
                  <strong>Fila {row.row_number}: {RESULT_LABELS[row.result] ?? row.result}</strong>
                  <small>{detailSummary(row.detail)}{row.rejection_reason ? ` · Rechazada: ${row.rejection_reason}` : ''}</small>
                </article>
              ))}
              {(openImport.rows ?? []).length === 0 && <p>Sin filas.</p>}
            </div>}
          </article>
        ))}
        {myImports.length === 0 && <p>Aún no has enviado importaciones.</p>}
      </div>
    </>}
  </section>;
}
