import { askConfirm } from '../lib/dialog';
import { useEffect, useRef, useState } from 'react';
import type { SubmitEvent } from 'react';
import { apiGet, apiPatch, apiPost, apiPut, apiUpload, ApiError, apiUrl, getAccessToken } from '../lib/api';
import type { FileUploadOut, TemplateBlock, TemplateOut, TemplateVersionOut } from '../lib/types';

const KINDS = ['constancia', 'invitacion', 'invitacion_comercial', 'propuesta', 'contrato', 'nutricion'];
const BLOCK_TYPES: TemplateBlock['tipo'][] = ['texto', 'texto_formato', 'clausula'];
const THEME_KEY = 'templates.theme';

interface ThemeValue {
  marca_nombre: string;
  marca_subtitulo: string;
  firma_pie: string;
  color_dorado: string;
  color_oscuro: string;
  logo_key: string;
}

const THEME_DEFAULTS: ThemeValue = {
  marca_nombre: '',
  marca_subtitulo: '',
  firma_pie: '',
  color_dorado: '#F5B301',
  color_oscuro: '#3A3A3A',
  logo_key: '',
};

type FocusField = { kind: 'subject' } | { kind: 'body' } | { kind: 'block'; id: string } | null;

const VARIABLE_RE = /\{\{\s*([^{}]+?)\s*\}\}/g;

/** Validador del editor (`docs/07` §6): sintaxis y variables fuera de la lista blanca. */
function validateContent(channel: 'pdf' | 'correo_texto', blocks: TemplateBlock[], bodyText: string, variables: string[]): string[] {
  const errors: string[] = [];
  const allowed = new Set(variables);
  const checkText = (label: string, text: string) => {
    if (text.includes('{%') || text.includes('%}') || text.includes('{#')) {
      errors.push(`${label}: la sintaxis de plantilla {% %} no está permitida.`);
    }
    for (const match of text.matchAll(VARIABLE_RE)) {
      const name = match[1].trim();
      if (!allowed.has(name)) errors.push(`${label}: la variable «${name}» no está en la lista permitida.`);
    }
  };
  if (channel === 'correo_texto') {
    if (!bodyText.trim()) errors.push('El cuerpo del correo es obligatorio.');
    checkText('Cuerpo', bodyText);
    return errors;
  }
  if (blocks.length === 0) errors.push('Agrega al menos un bloque.');
  const seen = new Set<string>();
  for (const block of blocks) {
    const id = String(block.id ?? '').trim();
    if (!id) errors.push('Cada bloque necesita un id.');
    else if (seen.has(id)) errors.push(`El id «${id}» está repetido.`);
    else seen.add(id);
    if (!BLOCK_TYPES.includes(block.tipo)) errors.push(`Bloque ${id || 'sin id'}: tipo no permitido.`);
    if (!block.contenido.trim()) errors.push(`Bloque ${id || 'sin id'}: el contenido es obligatorio.`);
    checkText(`Bloque ${id || 'sin id'}`, block.contenido);
  }
  return errors;
}

function toBlocks(body: TemplateBlock[] | Record<string, unknown> | string | null): TemplateBlock[] {
  if (Array.isArray(body)) {
    return body.map((block) => ({
      id: block.id ?? '',
      tipo: (BLOCK_TYPES.includes(block.tipo) ? block.tipo : 'texto'),
      contenido: block.contenido ?? '',
      locked: Boolean(block.locked),
    }));
  }
  return [];
}

/**
 * Plantillas (`docs/03` §3.6): editor por bloques con «Insertar variable»,
 * validador, cláusulas con interruptor «Bloqueado», «Duplicar», «Archivar»,
 * «Restaurar versión», «Marcar como predeterminada» y «Tema y marca».
 */
export default function TemplatesPanel() {
  const [templates, setTemplates] = useState<TemplateOut[]>([]);
  const [selected, setSelected] = useState<TemplateOut | null>(null);
  const [versions, setVersions] = useState<TemplateVersionOut[]>([]);
  const [name, setName] = useState('');
  const [subject, setSubject] = useState('');
  const [blocks, setBlocks] = useState<TemplateBlock[]>([]);
  const [bodyText, setBodyText] = useState('');
  const [variables, setVariables] = useState<string[]>([]);
  const [theme, setTheme] = useState<ThemeValue>(THEME_DEFAULTS);
  const [logoFile, setLogoFile] = useState<File | null>(null);
  const [focusField, setFocusField] = useState<FocusField>(null);
  const [validationErrors, setValidationErrors] = useState<string[]>([]);
  const [previewUrl, setPreviewUrl] = useState('');
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const textRefs = useRef<Record<string, HTMLTextAreaElement | HTMLInputElement | null>>({});

  async function load() {
    const response = await apiGet<{ items: TemplateOut[] }>('/v1/admin/templates', { auth: true });
    setTemplates(response.items);
  }

  useEffect(() => {
    void load().catch(() => setError('No se pudieron cargar las plantillas.'));
    void apiGet<{ items: string[] }>('/v1/admin/templates/variables', { auth: true })
      .then((response) => setVariables(response.items))
      .catch(() => setVariables([]));
    void apiGet<{ value?: ThemeValue } & ThemeValue>(`/v1/admin/settings/${THEME_KEY}`, { auth: true })
      .then((response) => setTheme({ ...THEME_DEFAULTS, ...(response.value ?? response) }))
      .catch(() => setTheme(THEME_DEFAULTS));
  }, []);

  async function selectTemplate(template: TemplateOut) {
    setSelected(template); setError(''); setNotice(''); setValidationErrors([]);
    try {
      const rows = (await apiGet<{ items: TemplateVersionOut[] }>(`/v1/admin/templates/${template.id}/versions`, { auth: true })).items;
      setVersions(rows);
      loadVersionIntoEditor(rows.find((row) => row.id === template.current_version_id) ?? rows.at(-1), template.channel);
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      setPreviewUrl('');
    } catch { setError('No se pudo cargar el historial de versiones.'); }
  }

  /** Carga una versión en el editor («Editar como nueva versión»). */
  function loadVersionIntoEditor(version: TemplateVersionOut | undefined, channel: 'pdf' | 'correo_texto') {
    setSubject(version?.subject ?? '');
    if (channel === 'correo_texto') {
      setBodyText(typeof version?.body === 'string' ? version.body : '');
      setBlocks([]);
    } else {
      setBlocks(toBlocks(version?.body ?? null));
      setBodyText('');
    }
  }

  /** «Insertar variable» (`docs/03` §3.6): inserta en el cursor del campo activo. */
  function insertVariable(variable: string) {
    const token = `{{ ${variable} }}`;
    const key = focusField?.kind === 'block' ? `block:${focusField.id}` : focusField?.kind ?? 'body';
    const element = textRefs.current[key];
    const apply = (text: string) => {
      if (focusField?.kind === 'block') {
        setBlocks((rows) => rows.map((row) => String(row.id) === focusField.id ? { ...row, contenido: text } : row));
      } else if (focusField?.kind === 'subject') {
        setSubject(text);
      } else {
        setBodyText(text);
      }
    };
    if (element && 'value' in element) {
      const start = element.selectionStart ?? element.value.length;
      const end = element.selectionEnd ?? start;
      apply(element.value.slice(0, start) + token + element.value.slice(end));
    } else if (focusField?.kind === 'block') {
      setBlocks((rows) => rows.map((row) => String(row.id) === focusField.id ? { ...row, contenido: row.contenido + token } : row));
    } else if (blocks.length > 0 && focusField?.kind !== 'subject') {
      // Sin foco: se inserta al final del último bloque del editor PDF.
      setBlocks((rows) => rows.map((row, index) => index === rows.length - 1 ? { ...row, contenido: row.contenido + token } : row));
    } else {
      setBodyText((text) => text + token);
    }
  }

  async function createTemplate(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault(); const formElement = event.currentTarget; const form = new FormData(formElement); setBusy(true); setError('');
    try {
      const created = await apiPost<TemplateOut>('/v1/admin/templates', {
        name: String(form.get('name')).trim(), kind: String(form.get('kind')),
        channel: String(form.get('channel')),
        is_default: false,
      }, { auth: true });
      await load();
      await selectTemplate(created);
      setName(created.name);
      setNotice('Plantilla creada. El editor cargó el contenido inicial del diseño EXPOINCO.');
      formElement.reset();
    } catch { setError('No se pudo crear la plantilla. Revisa el tipo y canal.'); }
    finally { setBusy(false); }
  }

  async function renameTemplate() {
    if (!selected) return;
    setBusy(true); setError('');
    try {
      const updated = await apiPatch<TemplateOut>(`/v1/admin/templates/${selected.id}`, { name: name.trim() }, { auth: true });
      setSelected(updated);
      setTemplates((rows) => rows.map((row) => row.id === updated.id ? updated : row));
      setNotice('Plantilla renombrada.');
    } catch { setError('No se pudo renombrar la plantilla.'); }
    finally { setBusy(false); }
  }

  async function saveVersion(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault(); if (!selected) return; setBusy(true); setError(''); setValidationErrors([]);
    const isCorreo = selected.channel === 'correo_texto';
    const problems = validateContent(selected.channel, blocks, bodyText, variables);
    if (problems.length) {
      setValidationErrors(problems);
      setBusy(false);
      return;
    }
    try {
      const created = await apiPost<TemplateVersionOut>(`/v1/admin/templates/${selected.id}/versions`, {
        subject: subject.trim() || null,
        body: isCorreo ? bodyText : blocks.map((block) => ({ id: block.id, tipo: block.tipo, contenido: block.contenido, locked: block.locked })),
        variables_used: [],
      }, { auth: true });
      setVersions((rows) => [...rows, created]);
      setNotice(`Versión ${created.version} guardada como borrador.`);
    } catch { setError('No se pudo guardar la versión. Revisa el contenido de los bloques.'); }
    finally { setBusy(false); }
  }

  async function publish(versionId: number) {
    if (!selected || !await askConfirm('Publicar aprueba esta versión para que los ejecutivos la usen. ¿Continuar?')) return;
    setBusy(true); setError('');
    try {
      const updated = await apiPost<TemplateOut>(`/v1/admin/templates/${selected.id}/publish`, { version_id: versionId }, { auth: true });
      setSelected(updated); setTemplates((rows) => rows.map((row) => row.id === updated.id ? updated : row));
      setNotice('Versión publicada y aprobada.');
    } catch { setError('No se pudo publicar. Verifica que el asunto y las cláusulas estén completos.'); }
    finally { setBusy(false); }
  }

  async function preview(versionId?: number) {
    if (!selected) { setError('Elige una plantilla para la vista previa.'); return; }
    setBusy(true); setError('');
    try {
      const response = await fetch(apiUrl(`/v1/admin/templates/${selected.id}/preview`), {
        method: 'POST', headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${getAccessToken() ?? ''}` },
        credentials: 'include', body: JSON.stringify({ version_id: versionId ?? null }),
      });
      if (!response.ok) throw new Error('preview_failed');
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      setPreviewUrl(URL.createObjectURL(await response.blob()));
    } catch {
      setError('No se pudo generar la vista previa. Si el cuerpo no cabe en una hoja, recorta el contenido.');
    } finally { setBusy(false); }
  }

  async function duplicateSelected() {
    if (!selected) return;
    setBusy(true); setError('');
    try {
      const clone = await apiPost<TemplateOut>(`/v1/admin/templates/${selected.id}/duplicate`, undefined, { auth: true });
      await load();
      await selectTemplate(clone);
      setName(clone.name);
      setNotice('Plantilla duplicada como borrador.');
    } catch { setError('No se pudo duplicar la plantilla.'); }
    finally { setBusy(false); }
  }

  async function archiveSelected() {
    if (!selected || !await askConfirm(`¿Archivar la plantilla «${selected.name}»? Dejará de estar disponible sin eliminarse.`)) return;
    setBusy(true); setError('');
    try {
      const updated = await apiPost<TemplateOut>(`/v1/admin/templates/${selected.id}/archive`, undefined, { auth: true });
      setSelected(updated); setTemplates((rows) => rows.map((row) => row.id === updated.id ? updated : row));
      setNotice('Plantilla archivada.');
    } catch { setError('No se pudo archivar la plantilla.'); }
    finally { setBusy(false); }
  }

  async function restoreVersion(versionId: number) {
    if (!selected || !await askConfirm('¿Restaurar esta versión? Volverá a ser la vigente.')) return;
    setBusy(true); setError('');
    try {
      const updated = await apiPost<TemplateOut>(`/v1/admin/templates/${selected.id}/restore-version`, { version_id: versionId }, { auth: true });
      setSelected(updated); setTemplates((rows) => rows.map((row) => row.id === updated.id ? updated : row));
      setNotice('Versión restaurada.');
    } catch { setError('No se pudo restaurar la versión.'); }
    finally { setBusy(false); }
  }

  async function markDefault() {
    if (!selected) return;
    setBusy(true); setError('');
    try {
      const updated = await apiPost<TemplateOut>(`/v1/admin/templates/${selected.id}/default`, undefined, { auth: true });
      setSelected(updated); setTemplates((rows) => rows.map((row) => row.id === updated.id ? updated : row));
      setNotice('Plantilla marcada como predeterminada de su tipo.');
    } catch { setError('No se pudo marcar como predeterminada.'); }
    finally { setBusy(false); }
  }

  async function publishTheme() {
    setBusy(true); setError('');
    try {
      // Logo cargable (`docs/03` §3.6): se sube a R2 (`docs/08`) y viaja como data URI en el PDF.
      let nextTheme = theme;
      if (logoFile) {
        const uploaded = await apiUpload<FileUploadOut>('/v1/admin/files', logoFile, { purpose: 'logo' });
        nextTheme = { ...theme, logo_key: uploaded.key };
        setTheme(nextTheme);
        setLogoFile(null);
      }
      await apiPut(`/v1/admin/settings/${THEME_KEY}`, { value: nextTheme }, { auth: true });
      setNotice('Tema publicado. Las próximas vistas previas y documentos usan estos colores, textos y logo.');
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo publicar el tema.');
    } finally { setBusy(false); }
  }

  const isCorreo = selected?.channel === 'correo_texto';

  return <section>
    <h1>Plantillas EXPOINCO</h1>
    {error && <p role="alert">{error}</p>}{notice && <p role="status">{notice}</p>}
    <form className="panel-edit-form" onSubmit={createTemplate}>
      <h2>Nueva plantilla</h2>
      <label>Nombre<input name="name" required maxLength={120} /></label>
      <label>Tipo<select name="kind">{KINDS.map((kind) => <option key={kind} value={kind}>{kind.replaceAll('_', ' ')}</option>)}</select></label>
      <label>Canal<select name="channel"><option value="pdf">PDF</option><option value="correo_texto">Correo de texto</option></select></label>
      <p className="panel-hint">El diseño PDF EXPOINCO se asigna por tipo: membrete corporativo o invitación comercial.</p>
      <button className="btn btn-primary" disabled={busy}>Crear borrador</button>
    </form>
    <div className="panel-list">{templates.map((item) => <button key={item.id} onClick={() => { void selectTemplate(item); setName(item.name); }}><strong>{item.name}</strong><span>{item.kind.replaceAll('_', ' ')} · {item.channel === 'pdf' ? 'PDF' : 'Correo'}</span><small>{item.status} · versión #{item.current_version_id ?? '—'}{item.is_default ? ' · predeterminada' : ''}</small></button>)}</div>

    {selected && <section className="panel-card" aria-label={`Editar ${selected.name}`}>
      <h2>{selected.name}</h2>
      <p>Diseño: EXPOINCO · {selected.layout_ref ?? (selected.kind.includes('invitacion') ? 'invitacion' : 'membrete')} · estado {selected.status}{selected.is_default ? ' · predeterminada' : ''}. Publicar una versión la aprueba; los ejecutivos solo usan plantillas activas.</p>
      <div className="panel-steps-actions">
        <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => void duplicateSelected()}>Duplicar</button>
        <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => void archiveSelected()}>Archivar</button>
        <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => void markDefault()}>Marcar como predeterminada</button>
        <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => void preview()}>Vista previa</button>
      </div>

      <form className="panel-edit-form" onSubmit={saveVersion}>
        <label>Nombre<input value={name} onChange={(event) => setName(event.target.value)} required maxLength={120} onBlur={() => void renameTemplate()} /></label>
        {isCorreo && <label>Asunto<input ref={(element) => { textRefs.current['subject'] = element; }} onFocus={() => setFocusField({ kind: 'subject' })} value={subject} onChange={(event) => setSubject(event.target.value)} maxLength={200} /></label>}
        {/* «Insertar variable» (`docs/03` §3.6, `docs/07` §5). */}
        <label>Insertar variable
          <select value="" onChange={(event) => { if (event.target.value) insertVariable(event.target.value); event.target.value = ''; }}>
            <option value="">Elegir variable…</option>
            {variables.map((variable) => <option key={variable} value={variable}>{`{{ ${variable} }}`}</option>)}
          </select>
        </label>
        {isCorreo ? (
          <label>Cuerpo del correo
            <textarea ref={(element) => { textRefs.current['body'] = element; }} onFocus={() => setFocusField({ kind: 'body' })} rows={12} value={bodyText} onChange={(event) => setBodyText(event.target.value)} />
          </label>
        ) : <>
          <h3>Editor por bloques</h3>
          <p className="panel-hint">Cada bloque tiene id, tipo y contenido. En los contratos, las cláusulas pueden marcarse como «Bloqueadas» (el ejecutivo no las edita al generar documentos).</p>
          {blocks.map((block) => (
            <div className="panel-card" key={String(block.id)}>
              <div className="panel-line-row">
                <label>Id<input value={String(block.id)} onChange={(event) => setBlocks((rows) => rows.map((row) => row === block ? { ...row, id: event.target.value } : row))} maxLength={40} /></label>
                <label>Tipo<select value={block.tipo} onChange={(event) => {
                  const tipo = event.target.value as TemplateBlock['tipo'];
                  setBlocks((rows) => rows.map((row) => row === block ? { ...row, tipo, locked: tipo === 'clausula' ? row.locked : false } : row));
                }}>{BLOCK_TYPES.map((tipo) => <option key={tipo} value={tipo}>{tipo.replaceAll('_', ' ')}</option>)}</select></label>
                <button type="button" className="btn is-danger" onClick={() => setBlocks((rows) => rows.filter((row) => row !== block))}>Quitar bloque</button>
              </div>
              <label>Contenido
                <textarea ref={(element) => { textRefs.current[`block:${String(block.id)}`] = element; }} onFocus={() => setFocusField({ kind: 'block', id: String(block.id) })} rows={4} value={block.contenido} onChange={(event) => setBlocks((rows) => rows.map((row) => row === block ? { ...row, contenido: event.target.value } : row))} />
              </label>
              {block.tipo === 'clausula' && (
                <label className="panel-check">
                  <input type="checkbox" checked={block.locked} onChange={(event) => setBlocks((rows) => rows.map((row) => row === block ? { ...row, locked: event.target.checked } : row))} /> Bloqueado
                </label>
              )}
            </div>
          ))}
          <button type="button" className="btn btn-secondary" onClick={() => setBlocks((rows) => [...rows, { id: `bloque_${rows.length + 1}`, tipo: 'texto', contenido: '', locked: false }])}>Agregar bloque</button>
        </>}
        {validationErrors.length > 0 && <ul role="alert">{validationErrors.map((problem) => <li key={problem}>{problem}</li>)}</ul>}
        <button className="btn btn-primary" disabled={busy}>Guardar nueva versión</button>
      </form>

      <h3>Versiones</h3><div className="panel-list">{versions.map((version) => {
        const isPublished = Boolean(version.approved_by) || selected.current_version_id === version.id;
        const isCurrent = selected.current_version_id === version.id;
        return <article key={version.id}><strong>Versión {version.version}</strong><small>{isPublished ? 'Publicada/aprobada' : 'Borrador'} · {version.subject ?? 'Sin asunto'}{isCurrent ? ' · vigente' : ''}</small><div className="panel-steps-actions">
          <button className="btn btn-secondary" disabled={busy} onClick={() => loadVersionIntoEditor(version, selected.channel)}>Editar como nueva versión</button>
          <button className="btn btn-secondary" disabled={busy || selected.channel !== 'pdf'} onClick={() => void preview(version.id)}>Vista previa</button>
          {!isPublished && <button className="btn btn-primary" disabled={busy} onClick={() => void publish(version.id)}>Publicar versión</button>}
          {!isCurrent && <button className="btn btn-secondary" disabled={busy} onClick={() => void restoreVersion(version.id)}>Restaurar versión</button>}
        </div></article>;
      })}</div>
      {previewUrl && <iframe className="panel-pdf-preview" title="Vista previa de plantilla" src={previewUrl} />}
    </section>}

    {/* «Tema y marca» (`docs/03` §3.6): logo y tipografías son fijos del layout. */}
    <section className="panel-card" aria-label="Tema y marca">
      <h2>Tema y marca</h2>
      <p className="panel-hint">Color dorado y oscuro, textos de encabezado y pie. El logo y las tipografías viven en el layout del repositorio.</p>
      <form className="panel-edit-form" onSubmit={(event) => { event.preventDefault(); void publishTheme(); }}>
        <label>Texto de encabezado (marca)<input value={theme.marca_nombre} onChange={(event) => setTheme({ ...theme, marca_nombre: event.target.value })} maxLength={120} placeholder="Expo Inmobiliaria y Construcción Internacional" /></label>
        <label>Subtítulo de marca<input value={theme.marca_subtitulo} onChange={(event) => setTheme({ ...theme, marca_subtitulo: event.target.value })} maxLength={120} placeholder="Organiza EMC Producciones, LLC en Florida" /></label>
        <label>Texto de pie (firma)<input value={theme.firma_pie} onChange={(event) => setTheme({ ...theme, firma_pie: event.target.value })} maxLength={120} placeholder="EXPOINCO Internacional" /></label>
        <label>Logo (PNG o JPG, máx. 10 MB)<input type="file" accept=".png,.jpg,.jpeg,.webp" onChange={(event) => setLogoFile(event.currentTarget.files?.[0] ?? null)} /></label>
        <p className="panel-hint">{theme.logo_key ? 'Logo cargado desde el panel.' : 'Se usa el logo del diseño EXPOINCO.'}{logoFile ? ' Se subirá al publicar el tema.' : ''}</p>
        <label>Color dorado<input type="color" value={theme.color_dorado} onChange={(event) => setTheme({ ...theme, color_dorado: event.target.value })} /></label>
        <label>Color oscuro<input type="color" value={theme.color_oscuro} onChange={(event) => setTheme({ ...theme, color_oscuro: event.target.value })} /></label>
        <div className="panel-steps-actions">
          <button className="btn btn-primary" disabled={busy}>Publicar tema</button>
          <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => void preview()}>Vista previa</button>
        </div>
      </form>
    </section>
  </section>;
}
