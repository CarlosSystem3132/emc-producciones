import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { apiGet, apiPost, apiUrl, getAccessToken } from '../lib/api';
import type { TemplateOut, TemplateVersionOut } from '../lib/types';

const KINDS = ['constancia', 'invitacion', 'invitacion_comercial', 'propuesta', 'contrato', 'nutricion'];

export default function TemplatesPanel() {
  const [templates, setTemplates] = useState<TemplateOut[]>([]);
  const [selected, setSelected] = useState<TemplateOut | null>(null);
  const [versions, setVersions] = useState<TemplateVersionOut[]>([]);
  const [subject, setSubject] = useState('');
  const [body, setBody] = useState('[]');
  const [previewUrl, setPreviewUrl] = useState('');
  const [publishedVersionId, setPublishedVersionId] = useState<number | null>(null);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  async function load() {
    const response = await apiGet<{ items: TemplateOut[] }>('/v1/admin/templates', { auth: true });
    setTemplates(response.items);
  }
  useEffect(() => { void load().catch(() => setError('No se pudieron cargar las plantillas.')); }, []);
  async function selectTemplate(template: TemplateOut) {
    setSelected(template); setError(''); setNotice('');
    try {
      const rows = (await apiGet<{ items: TemplateVersionOut[] }>(`/v1/admin/templates/${template.id}/versions`, { auth: true })).items;
      setVersions(rows);
      const current = rows.find((row) => row.id === template.current_version_id) ?? rows.at(-1);
      setSubject(current?.subject ?? '');
      setBody(current ? (typeof current.body === 'string' ? current.body : JSON.stringify(current.body ?? [], null, 2)) : '[]');
      setPublishedVersionId(template.current_version_id);
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      setPreviewUrl('');
    }
    catch { setError('No se pudo cargar el historial de versiones.'); }
  }
  async function createTemplate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); const formElement = event.currentTarget; const form = new FormData(formElement); setBusy(true); setError('');
    try {
      const created = await apiPost<TemplateOut>('/v1/admin/templates', {
        name: String(form.get('name')).trim(), kind: String(form.get('kind')),
        channel: String(form.get('channel')),
        is_default: false,
      }, { auth: true });
      await load();
      await selectTemplate(created);
      setNotice('Plantilla creada. El editor cargó el contenido inicial del diseño EXPOINCO.');
      formElement.reset();
    } catch { setError('No se pudo crear la plantilla. Revisa el tipo y canal.'); }
    finally { setBusy(false); }
  }
  async function saveVersion(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); if (!selected) return; setBusy(true); setError('');
    try {
      const content = selected.channel === 'correo_texto' ? body : JSON.parse(body);
      const created = await apiPost<TemplateVersionOut>(`/v1/admin/templates/${selected.id}/versions`, {
        subject: subject.trim() || null, body: content, variables_used: [],
      }, { auth: true });
      setVersions((rows) => [...rows, created]); setBody(JSON.stringify(created.body, null, 2)); setNotice(`Versión ${created.version} guardada como borrador.`);
    } catch (reason) { setError(reason instanceof SyntaxError ? 'El cuerpo debe ser JSON válido para una plantilla PDF.' : 'No se pudo guardar la versión.'); }
    finally { setBusy(false); }
  }
  async function publish(versionId: number) {
    if (!selected || !window.confirm('Publicar aprueba esta versión para que los ejecutivos la usen. ¿Continuar?')) return;
    setBusy(true); setError('');
    try {
      const updated = await apiPost<TemplateOut>(`/v1/admin/templates/${selected.id}/publish`, { version_id: versionId }, { auth: true });
      setSelected(updated); setTemplates((rows) => rows.map((row) => row.id === updated.id ? updated : row));
      setPublishedVersionId(versionId);
      setNotice('Versión publicada y aprobada.');
    } catch { setError('No se pudo publicar. Verifica que el asunto y las cláusulas estén completos.'); }
    finally { setBusy(false); }
  }
  async function preview(versionId: number) {
    if (!selected) return;
    setBusy(true); setError('');
    try {
      const response = await fetch(apiUrl(`/v1/admin/templates/${selected.id}/preview`), {
        method: 'POST', headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${getAccessToken() ?? ''}` },
        credentials: 'include', body: JSON.stringify({ version_id: versionId }),
      });
      if (!response.ok) throw new Error('preview_failed');
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      setPreviewUrl(URL.createObjectURL(await response.blob()));
    } catch { setError('No se pudo generar la vista previa.'); }
    finally { setBusy(false); }
  }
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
    <div className="panel-list">{templates.map((item) => <button key={item.id} onClick={() => void selectTemplate(item)}><strong>{item.name}</strong><span>{item.kind} · {item.channel}</span><small>{item.status} · versión actual #{item.current_version_id ?? '—'}</small></button>)}</div>
    {selected && <section className="panel-modal" aria-label={`Editar ${selected.name}`}>
      <h2>{selected.name}</h2><p>Diseño: EXPOINCO · {selected.layout_ref ?? (selected.kind.includes('invitacion') ? 'invitacion' : 'membrete')}. Publicar una versión la aprueba. Los ejecutivos solo verán plantillas activas.</p>
      <form className="panel-edit-form" onSubmit={saveVersion}>
        <label>Asunto<input value={subject} onChange={(event) => setSubject(event.target.value)} maxLength={200} /></label>
        <label>{selected.channel === 'pdf' ? 'Bloques (JSON)' : 'Cuerpo de correo'}<textarea rows={12} value={body} onChange={(event) => setBody(event.target.value)} /></label>
        <button className="btn btn-primary" disabled={busy}>Guardar nueva versión</button>
      </form>
      <h3>Versiones</h3><div className="panel-list">{versions.map((version) => { const isPublished = Boolean(version.approved_by) || publishedVersionId === version.id; return <article key={version.id}><strong>Versión {version.version}</strong><small>{isPublished ? 'Publicada/aprobada' : 'Borrador'} · {version.subject ?? 'Sin asunto'}</small><div className="panel-steps-actions"><button className="btn btn-secondary" disabled={busy} onClick={() => { setSubject(version.subject ?? ''); setBody(typeof version.body === 'string' ? version.body : JSON.stringify(version.body, null, 2)); }}>Editar como nueva versión</button><button className="btn btn-secondary" disabled={busy || selected.channel !== 'pdf'} onClick={() => void preview(version.id)}>Vista previa</button>{!isPublished && <button className="btn btn-primary" disabled={busy} onClick={() => void publish(version.id)}>Publicar versión</button>}</div></article>; })}</div>
      {previewUrl && <iframe className="panel-pdf-preview" title="Vista previa de plantilla" src={previewUrl} />}
    </section>}
  </section>;
}
