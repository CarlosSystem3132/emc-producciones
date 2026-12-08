import { useState } from 'react';
import { apiDownload, apiPost, apiUpload, ApiError } from '../lib/api';
import type { ExecutiveOut, ImportOut, ImportParseOut, UserOut } from '../lib/types';

const HEADERS = ['legal_name', 'rubro', 'contact_name', 'contact_position', 'contact_email', 'contact_whatsapp', 'contact_phone', 'city', 'country'];

const FIELD_LABELS: Record<string, string> = {
  legal_name: 'Empresa*',
  rubro: 'Rubro',
  contact_name: 'Nombre del contacto',
  contact_position: 'Cargo',
  contact_email: 'Correo',
  contact_whatsapp: 'WhatsApp',
  contact_phone: 'Teléfono',
  city: 'Ciudad',
  country: 'País*',
};

/** Alias de encabezados comunes para el mapeo automático (§3.2). */
const HEADER_ALIASES: Record<string, string[]> = {
  legal_name: ['empresa', 'razon_social', 'nombre_empresa', 'compania', 'razon social', 'social'],
  rubro: ['rubro', 'sector', 'actividad'],
  contact_name: ['contacto', 'nombre_contacto', 'nombre del contacto', 'nombre'],
  contact_position: ['cargo', 'puesto', 'position'],
  contact_email: ['correo', 'email', 'correo_electronico', 'correo electronico', 'mail'],
  contact_whatsapp: ['whatsapp', 'celular', 'movil', 'wsp'],
  contact_phone: ['telefono', 'phone', 'fono', 'fijo'],
  city: ['ciudad', 'localidad'],
  country: ['pais', 'country', 'nacionalidad'],
};

function normalizeHeader(value: string): string {
  return value
    .normalize('NFD')
    .replace(/[\u0300-\u036f]/g, '')
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '_')
    .replace(/^_+|_+$/g, '');
}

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

function downloadCsv(filename: string, content: string) {
  const link = document.createElement('a');
  link.href = URL.createObjectURL(new Blob([content], { type: 'text/csv;charset=utf-8' }));
  link.download = filename;
  link.click();
  URL.revokeObjectURL(link.href);
}

/** Predice el mapeo por nombre de columna y alias (`docs/03` §3.2). */
function guessMapping(headers: string[]): Record<string, string> {
  const normalized = new Map(headers.map((header) => [normalizeHeader(header), header]));
  const mapping: Record<string, string> = {};
  for (const target of HEADERS) {
    const candidates = [target, ...(HEADER_ALIASES[target] ?? [])];
    const hit = candidates.map(normalizeHeader).map((name) => normalized.get(name)).find(Boolean);
    mapping[target] = hit ?? '';
  }
  return mapping;
}

/**
 * Importar empresas (`docs/03` §3.2, `docs/06` AF-08): plantilla CSV, carga
 * `.csv` o `.xlsx` (5 MB), mapeo de columnas, asignación, vista previa con
 * válidas / duplicadas / errores y confirmación.
 */
export default function ImportCompaniesPanel({ user, executives, onDone }: { user: UserOut; executives: ExecutiveOut[]; onDone: () => Promise<void> }) {
  const [preview, setPreview] = useState<ImportOut | null>(null);
  const [parsed, setParsed] = useState<ImportParseOut | null>(null);
  const [mapping, setMapping] = useState<Record<string, string>>({});
  const [owner, setOwner] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const prefix = user.role === 'admin' ? '/v1/admin' : '/v1/exec';

  async function sendPreview(rows: Record<string, string>[], filename: string) {
    const result = await apiPost<ImportOut>(`${prefix}/imports`, { filename, rows }, { auth: true });
    setPreview(result);
    setParsed(null);
  }

  function buildMappedRows(): Record<string, string>[] {
    if (!parsed) return [];
    return parsed.rows.map((values) => {
      const entry: Record<string, string> = {};
      for (const target of HEADERS) {
        const source = mapping[target];
        const index = source ? parsed.headers.indexOf(source) : -1;
        entry[target] = index >= 0 ? (values[index] ?? '').trim() : '';
      }
      return entry;
    });
  }

  async function loadFile(file?: File) {
    if (!file) return;
    setError(''); setPreview(null); setParsed(null);
    if (file.size > 5 * 1024 * 1024) { setError('El archivo supera el máximo de 5 MB.'); return; }
    setBusy(true);
    try {
      const isCsv = file.name.toLowerCase().endsWith('.csv');
      if (isCsv) {
        // CSV con los encabezados de la plantilla: entra directo a la vista previa.
        const { headers, rows: values } = parseCsv(await file.text());
        const exact = HEADERS.every((header) => headers.includes(header));
        if (exact) {
          await sendPreview(values.map((row) => Object.fromEntries(headers.map((header, index) => [header, row[index] ?? '']))), file.name);
          return;
        }
        setParsed({ filename: file.name, headers, rows: values });
        setMapping(guessMapping(headers));
        return;
      }
      // `.xlsx` (o CSV con otros encabezados): paso de mapeo de columnas.
      const result = await apiUpload<ImportParseOut>(`${prefix}/imports/parse`, file);
      const exact = HEADERS.every((header) => result.headers.includes(header));
      if (exact) {
        await sendPreview(result.rows.map((row) => Object.fromEntries(result.headers.map((header, index) => [header, row[index] ?? '']))), file.name);
        return;
      }
      setParsed(result);
      setMapping(guessMapping(result.headers));
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : reason instanceof Error ? reason.message : 'No se pudo revisar el archivo.');
    } finally { setBusy(false); }
  }

  async function applyMapping() {
    if (!parsed) return;
    if (!mapping.legal_name || !mapping.country) {
      setError('Mapea al menos los campos Empresa y País.');
      return;
    }
    setBusy(true); setError('');
    try {
      await sendPreview(buildMappedRows(), parsed.filename ?? 'carga.xlsx');
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo procesar el mapeo.');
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
    <p>1) Descarga la plantilla y sube un <strong>CSV</strong> o <strong>XLSX</strong> de hasta 5 MB. 2) Si los encabezados no son los de la plantilla, se abre el <strong>mapeo de columnas</strong>. 3) Elige a quién asignar. 4) Revisa la vista previa (válidas, duplicados y errores) y confirma.</p>
    {error && <p role="alert">{error}</p>}
    <div className="panel-toolbar">
      <button className="btn btn-secondary" type="button" onClick={downloadTemplate}>Descargar plantilla CSV</button>
      <label className="btn btn-primary">Elegir archivo (CSV o XLSX)<input type="file" accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" hidden disabled={busy} onChange={(event) => void loadFile(event.currentTarget.files?.[0])} /></label>
      {user.role === 'admin' && <label>Asignar a<select value={owner} onChange={(event) => setOwner(event.target.value)}><option value="">Equitativamente</option>{executives.filter((item) => item.status === 'activo').map((item) => <option key={item.id} value={item.id}>{item.profile?.display_name ?? item.full_name}</option>)}</select></label>}
    </div>
    {busy && <p role="status">Procesando…</p>}
    {parsed && <>
      <h3>Mapeo de columnas</h3>
      <p role="status">«{parsed.filename}» tiene {parsed.rows.length} filas y estas columnas: {parsed.headers.join(' · ')}. Elige a qué campo corresponde cada una.</p>
      <div className="panel-edit-form">
        {HEADERS.map((target) => (
          <label key={target}>{FIELD_LABELS[target]}
            <select value={mapping[target] ?? ''} onChange={(event) => setMapping((current) => ({ ...current, [target]: event.target.value }))}>
              <option value="">— (sin asignar)</option>
              {parsed.headers.map((header) => <option key={header} value={header}>{header}</option>)}
            </select>
          </label>
        ))}
      </div>
      <div className="panel-toolbar">
        <button className="btn btn-primary" type="button" disabled={busy} onClick={() => void applyMapping()}>Continuar con este mapeo</button>
        <button className="btn btn-secondary" type="button" disabled={busy} onClick={() => { setParsed(null); setMapping({}); setError(''); }}>Cancelar</button>
      </div>
    </>}
    {preview && <>
      <p role="status">Vista previa: {preview.total} filas · {preview.ok} válidas · {preview.duplicates} posibles duplicados · {preview.errors} con error.</p>
      {rows.length > 0 && <div className="panel-list">{rows.map((item) => <article key={item.row_number}><strong>Fila {item.row_number}: {item.result}</strong><small>{JSON.stringify(item.detail ?? {})}</small></article>)}</div>}
      {preview.errors > 0 && <button className="btn btn-secondary" type="button" onClick={() => downloadCsv('errores-importacion.csv', `fila,resultado,detalle\n${rows.filter((item) => item.result === 'error').map((item) => `${item.row_number},${item.result},"${JSON.stringify(item.detail ?? {}).replaceAll('"', '""')}"`).join('\n')}`)}>Descargar errores</button>}
      <button className="btn btn-primary" type="button" disabled={busy || preview.ok + preview.duplicates === 0} onClick={() => void confirmImport()}>Confirmar {preview.ok + preview.duplicates} empresas</button>
    </>}
  </section>;
}
