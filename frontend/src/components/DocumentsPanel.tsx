import { askConfirm } from '../lib/dialog';
/**
 * Documentos: lista y asistente «Nuevo documento» (`docs/03` §3.7 y §3.7.1).
 *
 * Una sola ventana flotante con los 4 pasos (empresa, plantilla, contenido y
 * precio, vista previa y acción). El ejecutivo solo ve empresas de su cartera y
 * plantillas publicadas; publicar = aprobar (`AGENTS.md` regla 8).
 */

import { useEffect, useMemo, useState } from 'react';
import type { SubmitEvent } from 'react';
import { apiDownload, apiPost, apiPrefix, ApiError, fetchAllPages } from '../lib/api';
import { formatDate, formatDateTime } from '../lib/format';
import PanelModal from './PanelModal';
import type {
  BlockEditIn,
  Company,
  Contact,
  DocumentCreateIn,
  DocumentKind,
  DocumentLineIn,
  DocumentOut,
  ExecutiveOut,
  Package,
  SendDocumentResult,
  Stand,
  TemplateBlock,
  TemplateOut,
  UserOut,
} from '../lib/types';

const PDF_KINDS: DocumentKind[] = ['constancia', 'propuesta', 'contrato', 'invitacion_comercial'];

const KIND_LABELS: Record<string, string> = {
  constancia: 'Constancia',
  invitacion: 'Invitación por correo',
  invitacion_comercial: 'Invitación comercial',
  propuesta: 'Propuesta',
  contrato: 'Contrato',
  nutricion: 'Nutrición',
};

interface WizardState {
  step: number;
  companyId: number | null;
  contactId: number | null;
  templateId: number | null;
  lines: DocumentLineIn[];
  edits: Record<string, string>;
}

const EMPTY_WIZARD: WizardState = {
  step: 1,
  companyId: null,
  contactId: null,
  templateId: null,
  lines: [],
  edits: {},
};

interface Props {
  user: UserOut;
  companies: Company[];
  /** Ejecutivos para el filtro y el rótulo «creado por» (`docs/03` §3.7). */
  executives?: ExecutiveOut[];
  /** Empresa preseleccionada al abrir el asistente desde la ventana de la empresa. */
  wizardCompany?: number | null;
  onWizardCompanyHandled?: () => void;
  /** Abre la edición del contacto de la empresa (`docs/03` §3.7.1). */
  onEditContact?: (companyId: number, contactId: number | null) => void;
}

function blocksOf(template: TemplateOut | null): TemplateBlock[] {
  const body = template?.current_version?.body;
  return Array.isArray(body) ? (body as TemplateBlock[]) : [];
}

export default function DocumentsPanel({ user, companies, executives = [], wizardCompany, onWizardCompanyHandled, onEditContact }: Props) {
  const prefix = apiPrefix(user);
  const [documents, setDocuments] = useState<DocumentOut[]>([]);
  const [templates, setTemplates] = useState<TemplateOut[]>([]);
  const [stands, setStands] = useState<Stand[]>([]);
  const [packages, setPackages] = useState<Package[]>([]);
  const [contacts, setContacts] = useState<Contact[]>([]);
  const [selected, setSelected] = useState<DocumentOut | null>(null);
  /** Contacto destinatario del documento abierto (`docs/03` §3.7.1). */
  const [documentContact, setDocumentContact] = useState<Contact | null>(null);
  const [wizardOpen, setWizardOpen] = useState(false);
  const [wizard, setWizard] = useState<WizardState>(EMPTY_WIZARD);
  const [created, setCreated] = useState<DocumentOut | null>(null);
  const [sendResult, setSendResult] = useState<SendDocumentResult | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [filterKind, setFilterKind] = useState<string>('');
  const [filterStatus, setFilterStatus] = useState<string>('');
  const [filterExecutive, setFilterExecutive] = useState<string>('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function load() {
    const [documentRows, templateRows, standRows, packageRows] = await Promise.all([
      fetchAllPages<DocumentOut>(`${prefix}/documents`, { auth: true }),
      fetchAllPages<TemplateOut>(
        user.role === 'admin' ? '/v1/admin/templates' : '/v1/exec/templates',
        { auth: true },
      ),
      fetchAllPages<Stand>(`${prefix}/stands`, { auth: true }),
      fetchAllPages<Package>(
        user.role === 'admin' ? '/v1/admin/packages' : '/v1/public/packages',
        user.role === 'admin' ? { auth: true } : {},
      ),
    ]);
    setDocuments(documentRows);
    setTemplates(templateRows.filter((item) => item.channel === 'pdf'));
    setStands(standRows);
    setPackages(packageRows.map((item) => ({ ...item, active: true, sort_order: 0 })));
  }

  useEffect(() => {
    load().catch(() => setError('No se pudieron cargar los documentos.'));
    return () => {
      if (previewUrl) URL.revokeObjectURL(previewUrl);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (wizardCompany) {
      setWizardOpen(true);
      setWizard({ ...EMPTY_WIZARD, companyId: wizardCompany });
      setCreated(null);
      setSendResult(null);
      onWizardCompanyHandled?.();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [wizardCompany]);

  useEffect(() => {
    if (!selected) {
      setDocumentContact(null);
      return;
    }
    fetchAllPages<Contact>(`${prefix}/companies/${selected.company_id}/contacts`, { auth: true })
      .then((rows) => setDocumentContact(
        rows.find((item) => item.id === selected.contact_id)
        ?? rows.find((item) => item.is_primary)
        ?? rows[0]
        ?? null,
      ))
      .catch(() => setDocumentContact(null));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selected]);

  useEffect(() => {
    if (!wizard.companyId) {
      setContacts([]);
      return;
    }
    fetchAllPages<Contact>(`${prefix}/companies/${wizard.companyId}/contacts`, { auth: true })
      .then(setContacts)
      .catch(() => setContacts([]));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [wizard.companyId]);

  const wizardTemplate = useMemo(
    () => templates.find((item) => item.id === wizard.templateId) ?? null,
    [templates, wizard.templateId],
  );
  const wizardBlocks = blocksOf(wizardTemplate);
  const needsLines = wizardTemplate ? wizardTemplate.kind !== 'invitacion_comercial' : true;

  const filtered = documents.filter(
    (item) =>
      (!filterKind || item.kind === filterKind) && (!filterStatus || item.status === filterStatus)
      && (!filterExecutive || String(item.created_by ?? '') === filterExecutive),
  );

  /** «Creado por» (`docs/03` §3.7): nombre visible, nunca el número. */
  const creatorLabel = (document: DocumentOut): string => {
    if (document.created_by_kind === 'sistema') return 'Sistema';
    if (document.created_by === user.id) return user.full_name;
    const found = executives.find((row) => row.id === document.created_by);
    return found ? (found.profile?.display_name ?? found.full_name) : document.created_by ? `Usuario ${document.created_by}` : '—';
  };

  function updateWizard(patch: Partial<WizardState>) {
    setWizard((current) => ({ ...current, ...patch }));
    setError('');
    setSendResult(null);
  }

  function updateLine(index: number, patch: Partial<DocumentLineIn>) {
    setWizard((current) => ({
      ...current,
      lines: current.lines.map((line, position) => (position === index ? { ...line, ...patch } : line)),
    }));
  }

  async function generate(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!wizard.companyId || !wizard.templateId) return;
    setBusy(true);
    setError('');
    setSendResult(null);
    const editedBlocks: BlockEditIn[] = Object.entries(wizard.edits)
      .map(([id, contenido]) => ({ id, contenido }))
      .filter((edit) => {
        const original = wizardBlocks.find((block) => String(block.id) === edit.id);
        return !original || original.contenido !== edit.contenido;
      });
    const payload: DocumentCreateIn = {
      template_id: wizard.templateId,
      company_id: wizard.companyId,
      contact_id: wizard.contactId,
      lines: needsLines ? wizard.lines.map((line) => ({ ...line })) : [],
      edited_blocks: editedBlocks,
    };
    try {
      const document = await apiPost<DocumentOut>(`${prefix}/documents`, payload, { auth: true });
      setCreated(document);
      setDocuments((rows) => [document, ...rows]);
      updateWizard({ step: 4 });
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo generar el documento.');
    } finally {
      setBusy(false);
    }
  }

  async function download(documentId: number) {
    setBusy(true);
    setError('');
    try {
      const { blob, filename } = await apiDownload(`${prefix}/documents/${documentId}/download`, {
        auth: true,
      });
      const url = URL.createObjectURL(blob);
      const anchor = window.document.createElement('a');
      anchor.href = url;
      anchor.download = filename ?? `documento-${documentId}.pdf`;
      anchor.click();
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo descargar el PDF.');
    } finally {
      setBusy(false);
    }
  }

  async function preview(documentId: number) {
    setBusy(true);
    setError('');
    try {
      const { blob } = await apiDownload(`${prefix}/documents/${documentId}/download`, { auth: true });
      if (previewUrl) URL.revokeObjectURL(previewUrl);
      setPreviewUrl(URL.createObjectURL(blob));
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo abrir la vista previa.');
    } finally {
      setBusy(false);
    }
  }

  async function send(documentId: number) {
    setBusy(true);
    setError('');
    try {
      const result = await apiPost<SendDocumentResult>(`${prefix}/documents/${documentId}/send`, undefined, {
        auth: true,
      });
      setSendResult(result);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo enviar el documento.');
    } finally {
      setBusy(false);
    }
  }

  async function voidDocument(documentId: number) {
    if (!await askConfirm('¿Anular este documento? Los envíos pendientes se cancelarán.')) return;
    setBusy(true);
    setError('');
    try {
      const updated = await apiPost<DocumentOut>(`${prefix}/documents/${documentId}/void`, undefined, {
        auth: true,
      });
      setDocuments((rows) => rows.map((row) => (row.id === updated.id ? updated : row)));
      setSelected(updated);
      setCreated(updated);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo anular el documento.');
    } finally {
      setBusy(false);
    }
  }

  const selectedCompany = (id: number | null) => companies.find((item) => item.id === id) ?? null;
  const activeContact = contacts.find((item) => item.id === wizard.contactId) ?? contacts[0] ?? null;

  return (
    <section>
      <h1>Documentos</h1>
      {error && <p role="alert">{error}</p>}
      <div className="panel-toolbar">
        <button
          className="btn btn-primary"
          onClick={() => {
            setError('');
            setCreated(null);
            setSendResult(null);
            setWizard(EMPTY_WIZARD);
            setWizardOpen(true);
          }}
        >
          Nuevo documento
        </button>
        <label>
          Tipo
          <select value={filterKind} onChange={(event) => setFilterKind(event.target.value)}>
            <option value="">Todos</option>
            {PDF_KINDS.map((kind) => (
              <option key={kind} value={kind}>{KIND_LABELS[kind]}</option>
            ))}
          </select>
        </label>
        <label>
          Estado
          <select value={filterStatus} onChange={(event) => setFilterStatus(event.target.value)}>
            <option value="">Todos</option>
            <option value="generado">Generado</option>
            <option value="enviado">Enviado</option>
            <option value="anulado">Anulado</option>
          </select>
        </label>
        {user.role === 'admin' && (
          <label>
            Ejecutivo
            <select value={filterExecutive} onChange={(event) => setFilterExecutive(event.target.value)}>
              <option value="">Todos</option>
              {executives.map((row) => (
                <option key={row.id} value={row.id}>{row.profile?.display_name ?? row.full_name}</option>
              ))}
            </select>
          </label>
        )}
      </div>
      <div className="panel-list">
        {filtered.map((document) => (
          <button
            key={document.id}
            onClick={() => {
              setError('');
              setSelected(document);
              setSendResult(null);
            }}
          >
            <strong>{document.code}</strong>
            <span>{KIND_LABELS[document.kind] ?? document.kind}</span>
            <small>
              {selectedCompany(document.company_id)?.legal_name ?? `Empresa #${document.company_id}`} ·{' '}
              {document.status} · {document.created_at ? formatDate(document.created_at) : '—'} · creado por {creatorLabel(document)}
            </small>
          </button>
        ))}
        {filtered.length === 0 && <p>No hay documentos con ese filtro.</p>}
      </div>

      {wizardOpen && (
        <PanelModal onClose={() => { setWizardOpen(false); setWizard(EMPTY_WIZARD); }} label="Asistente Nuevo documento" backdropClose={!busy}>
            <span className="section-tag">Asistente</span>
            <h2>Nuevo documento</h2>
            <ol className="panel-steps">
              {['Empresa', 'Plantilla', 'Contenido y precio', 'Vista previa y acción'].map((label, index) => (
                <li key={label} className={wizard.step === index + 1 ? 'active' : ''}>
                  {label}
                </li>
              ))}
            </ol>
            {error && <p role="alert">{error}</p>}
            <form className="panel-edit-form" onSubmit={generate}>
              {wizard.step === 1 && (
                <>
                  <label>
                    Empresa
                    <select
                      required
                      value={wizard.companyId ?? ''}
                      onChange={(event) =>
                        updateWizard({ companyId: Number(event.target.value) || null, contactId: null })
                      }
                    >
                      <option value="">Elige una empresa</option>
                      {companies.map((company) => (
                        <option key={company.id} value={company.id}>{company.legal_name}</option>
                      ))}
                    </select>
                  </label>
                  <label>
                    Contacto destinatario
                    <select
                      value={wizard.contactId ?? ''}
                      onChange={(event) => updateWizard({ contactId: Number(event.target.value) || null })}
                    >
                      <option value="">Principal (o sin contacto)</option>
                      {contacts.map((contact) => (
                        <option key={contact.id} value={contact.id}>
                          {contact.full_name ?? 'Sin nombre'}{contact.email ? ` · ${contact.email}` : ''}
                        </option>
                      ))}
                    </select>
                  </label>
                  <button
                    type="button"
                    className="btn btn-primary"
                    disabled={!wizard.companyId}
                    onClick={() => updateWizard({ step: 2 })}
                  >
                    Siguiente
                  </button>
                </>
              )}

              {wizard.step === 2 && (
                <>
                  <label>
                    Plantilla publicada
                    <select
                      required
                      value={wizard.templateId ?? ''}
                      onChange={(event) => updateWizard({ templateId: Number(event.target.value) || null })}
                    >
                      <option value="">Elige una plantilla</option>
                      {templates
                        .filter((template) => template.status === 'activa' && PDF_KINDS.includes(template.kind))
                        .map((template) => (
                          <option key={template.id} value={template.id}>
                            {template.name} · {KIND_LABELS[template.kind] ?? template.kind}
                          </option>
                        ))}
                    </select>
                  </label>
                  <p className="panel-hint">
                    Solo se usan plantillas publicadas: publicar la versión ya la aprueba.
                  </p>
                  <div className="panel-steps-actions">
                    <button type="button" className="btn btn-secondary" onClick={() => updateWizard({ step: 1 })}>
                      Atrás
                    </button>
                    <button
                      type="button"
                      className="btn btn-primary"
                      disabled={!wizard.templateId}
                      onClick={() => updateWizard({ step: 3 })}
                    >
                      Siguiente
                    </button>
                  </div>
                </>
              )}

              {wizard.step === 3 && (
                <>
                  {needsLines && (
                    <>
                      <h3>Stands (máx. 3, sin bloquearlos)</h3>
                      {wizard.lines.map((line, index) => (
                        <div className="panel-line-row" key={index}>
                          <label>
                            Stand
                            <select
                              required
                              value={line.stand_id || ''}
                              onChange={(event) => updateLine(index, { stand_id: Number(event.target.value) })}
                            >
                              <option value="">Elige</option>
                              {stands.map((stand) => (
                                <option key={stand.id} value={stand.id}>
                                  {stand.code} · {stand.type} · {stand.area_m2} m²
                                </option>
                              ))}
                            </select>
                          </label>
                          <label>
                            Paquete
                            <select
                              value={line.package_id ?? ''}
                              onChange={(event) =>
                                updateLine(index, { package_id: Number(event.target.value) || null })
                              }
                            >
                              <option value="">Beneficios básicos</option>
                              {packages.map((item) => (
                                <option key={item.id} value={item.id}>
                                  {item.name} · {item.currency} {item.price}
                                </option>
                              ))}
                            </select>
                          </label>
                          <label>
                            Descuento (%)
                            <input
                              type="number"
                              min={0}
                              max={100}
                              step={0.01}
                              value={line.discount_pct ?? ''}
                              onChange={(event) =>
                                updateLine(index, {
                                  discount_pct: event.target.value === '' ? null : Number(event.target.value),
                                })
                              }
                            />
                          </label>
                          {/* Precio (`docs/03` §3.7.1): editable; el backend valida el rango. */}
                          <label>
                            Precio final
                            <input
                              type="number"
                              min={0}
                              step={0.01}
                              value={line.final_price ?? ''}
                              placeholder="Calculado"
                              onChange={(event) =>
                                updateLine(index, {
                                  final_price: event.target.value === '' ? null : Number(event.target.value),
                                })
                              }
                            />
                          </label>
                          <button
                            type="button"
                            className="btn btn-secondary"
                            onClick={() =>
                              updateWizard({ lines: wizard.lines.filter((_item, position) => position !== index) })
                            }
                          >
                            Quitar
                          </button>
                        </div>
                      ))}
                      <button
                        type="button"
                        className="btn btn-secondary"
                        disabled={wizard.lines.length >= 3}
                        onClick={() => updateWizard({ lines: [...wizard.lines, { stand_id: 0 }] })}
                      >
                        Agregar stand
                      </button>
                    </>
                  )}

                  <h3>Contenido</h3>
                  {wizardBlocks.length === 0 && <p>Esta plantilla no tiene bloques editables.</p>}
                  {wizardBlocks.map((block) => (
                    <label key={String(block.id)}>
                      {String(block.id)} {block.locked ? '· bloqueado' : ''}
                      <textarea
                        rows={3}
                        disabled={block.locked}
                        value={wizard.edits[String(block.id)] ?? block.contenido}
                        onChange={(event) =>
                          updateWizard({
                            edits: { ...wizard.edits, [String(block.id)]: event.target.value },
                          })
                        }
                      />
                    </label>
                  ))}
                  <p className="panel-hint">
                    Las variables se insertan entre {'{{'} y {'}}'}; las cláusulas bloqueadas no se editan.
                  </p>
                  <div className="panel-steps-actions">
                    <button type="button" className="btn btn-secondary" onClick={() => updateWizard({ step: 2 })}>
                      Atrás
                    </button>
                    <button type="submit" className="btn btn-primary" disabled={busy}>
                      {busy ? 'Generando…' : 'Generar documento'}
                    </button>
                  </div>
                </>
              )}

              {wizard.step === 4 && created && (
                <>
                  <p>
                    Documento <strong>{created.code}</strong> en estado «{created.status}».
                  </p>
                  {created.status === 'generado' && !activeContact?.email && (
                    <p className="panel-hint">
                      Agrega un correo al contacto para poder enviarlo.{' '}
                      <button
                        type="button"
                        className="btn btn-secondary"
                        onClick={() => onEditContact?.(created.company_id, activeContact?.id ?? null)}
                      >
                        Agregar un correo al contacto
                      </button>
                    </p>
                  )}
                  {sendResult && (
                    <p>
                      Encolado para {sendResult.to} con asunto «{sendResult.subject}». El envío sale
                      automáticamente desde el correo de EMC.
                    </p>
                  )}
                  <div className="panel-steps-actions">
                    <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => preview(created.id)}>
                      Vista previa
                    </button>
                    <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => download(created.id)}>
                      Descargar PDF
                    </button>
                    <button
                      type="button"
                      className="btn btn-primary"
                      disabled={busy || created.status !== 'generado' || !activeContact?.email}
                      onClick={async () => {
                        // `docs/03` §3.7.1: se muestran destinatario y asunto para confirmar.
                        const asunto = created.data_snapshot?.asunto
                          ? ` con asunto «${String(created.data_snapshot.asunto)}»`
                          : '';
                        if (await askConfirm(
                          `¿Enviar el documento ${created.code} a ${activeContact?.email}${asunto}? Sale automáticamente desde el buzón central EMC.`,
                        )) void send(created.id);
                      }}
                    >
                      Enviar por correo
                    </button>
                    {user.role === 'admin' && created.status !== 'anulado' && (
                      <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => voidDocument(created.id)}>
                        Anular
                      </button>
                    )}
                    <button
                      type="button"
                      className="btn btn-secondary"
                      onClick={() => {
                        setCreated(null);
                        setSendResult(null);
                        updateWizard({ step: 1, lines: [], edits: {}, templateId: null });
                      }}
                    >
                      Nuevo documento
                    </button>
                  </div>
                  {previewUrl && (
                    <iframe className="panel-pdf-preview" title="Vista previa del documento" src={previewUrl} />
                  )}
                </>
              )}
            </form>
        </PanelModal>
      )}

      {selected && (
        <PanelModal onClose={() => setSelected(null)} label="Documento">
            <span className="section-tag">Documento</span>
            <h2>{selected.code}</h2>
            <dl>
              <dt>Tipo</dt>
              <dd>{KIND_LABELS[selected.kind] ?? selected.kind}</dd>
              <dt>Empresa</dt>
              <dd>{selectedCompany(selected.company_id)?.legal_name ?? `Empresa #${selected.company_id}`}</dd>
              <dt>Estado</dt>
              <dd>{selected.status}</dd>
              <dt>Creado</dt>
              <dd>{selected.created_at ? formatDateTime(selected.created_at) : '—'} · {creatorLabel(selected)}</dd>
              <dt>Enviado</dt>
              <dd>{selected.sent_at ? formatDateTime(selected.sent_at) : '—'}</dd>
            </dl>
            {/* «Datos usados» (`docs/03` §3.7): valores con los que se generó. */}
            <details className="panel-history">
              <summary>Datos usados</summary>
              <ul>
                {selected.data_snapshot?.asunto && <li>Asunto: {String(selected.data_snapshot.asunto)}</li>}
                {Object.entries(selected.data_snapshot?.contexto ?? {}).map(([key, value]) => (
                  <li key={key}>{key}: {String(value)}</li>
                ))}
                {(selected.data_snapshot?.lineas ?? []).map((line) => (
                  <li key={line.stand_id}>Stand {line.stand_code}{line.package_id ? ' · con paquete' : ' · Beneficios básicos'}</li>
                ))}
              </ul>
            </details>
            {error && <p role="alert">{error}</p>}
            <div className="panel-steps-actions">
              <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => preview(selected.id)}>
                Vista previa
              </button>
              <button type="button" className="btn btn-primary" disabled={busy} onClick={() => download(selected.id)}>
                Descargar PDF
              </button>
              <button
                type="button"
                className="btn btn-secondary"
                disabled={busy || selected.status !== 'generado' || !documentContact?.email}
                onClick={async () => {
                  // `docs/03` §3.7.1: se muestran destinatario y asunto para confirmar.
                  const asunto = selected.data_snapshot?.asunto
                    ? ` con asunto «${String(selected.data_snapshot.asunto)}»`
                    : '';
                  if (await askConfirm(
                    `¿Enviar el documento ${selected.code} a ${documentContact?.email}${asunto}? Sale automáticamente desde el buzón central EMC.`,
                  )) void send(selected.id);
                }}
              >
                Enviar por correo
              </button>
              {user.role === 'admin' && selected.status !== 'anulado' && (
                <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => voidDocument(selected.id)}>
                  Anular
                </button>
              )}
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => {
                  setSelected(null);
                  setCreated(null);
                  setSendResult(null);
                  setWizard(EMPTY_WIZARD);
                  setWizardOpen(true);
                }}
              >
                Nuevo documento
              </button>
            </div>
            {/* `docs/03` §3.7.1: sin correo, el botón invita a editarlo. */}
            {selected.status === 'generado' && !documentContact?.email && (
              <p className="panel-hint">
                Agrega un correo al contacto para poder enviarlo.{' '}
                <button
                  type="button"
                  className="btn btn-secondary"
                  onClick={() => onEditContact?.(selected.company_id, documentContact?.id ?? null)}
                >
                  Agregar un correo al contacto
                </button>
              </p>
            )}
            {previewUrl && <iframe className="panel-pdf-preview" title="Vista previa del documento" src={previewUrl} />}
        </PanelModal>
      )}
    </section>
  );
}
