import { useState } from 'react';
import { apiDownload, apiPost } from '../lib/api';
import type { ExecutiveOut, ImportOut, UserOut } from '../lib/types';

const HEADERS = ['legal_name', 'rubro', 'contact_name', 'contact_position', 'contact_email', 'contact_whatsapp', 'contact_phone', 'city', 'country'];

function parseCsv(text: string): Record<string, string>[] {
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
  if (rows.length < 2) throw new Error('El CSV debe incluir encabezados y al menos una fila.');
  const headers = rows.shift()!.map((header) => header.trim().replace(/^\uFEFF/, ''));
  if (!headers.includes('legal_name') || !headers.includes('country')) {
    throw new Error(`Usa los encabezados de la plantilla: ${HEADERS.join(', ')}.`);
  }
  return rows.map((values) => Object.fromEntries(headers.map((header, index) => [header, (values[index] ?? '').trim()])));
}

function downloadCsv(filename: string, content: string) {
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob([content], { type: 'text/csv;charset=utf-8' }));
  link.download = filename;
  link.click();
  URL.revokeObjectURL(link.href);
}

export default function ImportCompaniesPanel({ user, executives, onDone }: { user: UserOut; executives: ExecutiveOut[]; onDone: () => Promise<void> }) {
  const [preview, setPreview] = useState<ImportOut | null>(null);
  const [owner, setOwner] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const prefix = user.role === 'admin' ? '/v1/admin' : '/v1/exec';

  async function loadFile(file?: File) {
    if (!file) return;
    setError(''); setPreview(null);
    if (file.size > 5 * 1024 * 1024) { setError('El archivo supera el máximo de 5 MB.'); return; }
    setBusy(true);
    try {
      const rows = parseCsv(await file.text());
      const result = await apiPost<ImportOut>(`${prefix}/imports`, { filename: file.name, rows }, { auth: true });
      setPreview(result);
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'No se pudo revisar el archivo.'); }
    finally { setBusy(false); }
  }

  async function downloadTemplate() {
    if (user.role === 'admin') {
      try {
        const { blob, filename } = await apiDownload('/v1/admin/imports/template', { auth: true });
        const link = document.createElement('a'); link.href = URL.createObjectURL(blob); link.download = filename ?? 'plantilla-empresas.csv'; link.click(); URL.revokeObjectURL(link.href);
        return;
      } catch { /* usa la plantilla local compatible */ }
    }
    downloadCsv('plantilla-empresas.csv', `${HEADERS.join(',')}\n`);
  }

  async function confirmImport() {
    if (!preview) return;
    setBusy(true); setError('');
    try {
      const ownerId = user.role === 'admin' && owner ? Number(owner) : null;
      await apiPost(`${prefix}/imports/${preview.id}/confirm`, { owner_executive_id: ownerId }, { auth: true });
      setPreview(null); await onDone();
    } catch (reason) { setError(reason instanceof Error ? reason.message : 'No se pudo confirmar la importación.'); }
    finally { setBusy(false); }
  }

  const rows = preview?.rows ?? [];
  return <section>
    <h2>Importar empresas</h2>
    <p>Sube un CSV de hasta 5 MB. La vista previa detecta errores y posibles duplicados antes de crear empresas.</p>
    {error && <p role="alert">{error}</p>}
    <div className="panel-toolbar">
      <button className="btn btn-secondary" type="button" onClick={downloadTemplate}>Descargar plantilla CSV</button>
      <label className="btn btn-primary">Elegir archivo CSV<input type="file" accept=".csv,text/csv" hidden disabled={busy} onChange={(event) => void loadFile(event.currentTarget.files?.[0])} /></label>
      {user.role === 'admin' && <label>Asignar a<select value={owner} onChange={(event) => setOwner(event.target.value)}><option value="">Equitativamente</option>{executives.filter((item) => item.status === 'activo').map((item) => <option key={item.id} value={item.id}>{item.profile?.display_name ?? item.full_name}</option>)}</select></label>}
    </div>
    {busy && <p role="status">Procesando…</p>}
    {preview && <>
      <p role="status">Vista previa: {preview.total} filas · {preview.ok} válidas · {preview.duplicates} posibles duplicados · {preview.errors} con error.</p>
      {rows.length > 0 && <div className="panel-list">{rows.map((item) => <article key={item.row_number}><strong>Fila {item.row_number}: {item.result}</strong><small>{JSON.stringify(item.detail ?? {})}</small></article>)}</div>}
      {preview.errors > 0 && <button className="btn btn-secondary" type="button" onClick={() => downloadCsv('errores-importacion.csv', `fila,resultado,detalle\n${rows.filter((item) => item.result === 'error').map((item) => `${item.row_number},${item.result},"${JSON.stringify(item.detail ?? {}).replaceAll('"', '""')}"`).join('\n')}`)}>Descargar errores</button>}
      <button className="btn btn-primary" type="button" disabled={busy || preview.ok + preview.duplicates === 0} onClick={() => void confirmImport()}>Confirmar {preview.ok + preview.duplicates} empresas</button>
    </>}
  </section>;
}
