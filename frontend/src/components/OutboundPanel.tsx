import { askConfirm } from '../lib/dialog';
/**
 * Envíos (solo administrador, `docs/03` §3.8): cola, lista de exclusión, cuentas
 * de envío, invitaciones y respuestas entrantes. El correo sale solo por n8n
 * desde el correo de EMC (`AGENTS.md` regla 4): aquí se observa y se administra
 * la cola, y las respuestas del buzón se correlacionan o pasan a revisión.
 */

import { useEffect, useState } from 'react';
import type { SubmitEvent } from 'react';
import { apiDelete, apiGet, apiPost, apiPut, ApiError, fetchAllPages } from '../lib/api';
import { formatDateTime } from '../lib/format';
import type { OutboundMessageOut, SenderAccountOut, SuppressionItem } from '../lib/types';

type OutboundTab = 'cola' | 'exclusion' | 'cuentas' | 'invitaciones' | 'entrantes';

interface InboundMessageOut {
  id: number;
  message_id: string;
  from_address: string;
  to_address: string;
  subject: string;
  body_text: string;
  received_at: string | null;
  status: string;
  company_id: number | null;
  company_name: string | null;
  contact_id: number | null;
  lead_id: number | null;
  assigned_executive_id: number | null;
  executive_name: string | null;
  processed_at: string | null;
}

const STATUS_LABELS: Record<string, string> = {
  en_cola: 'En cola',
  enviando: 'Enviando',
  enviado: 'Enviado',
  fallido: 'Fallido',
  cancelado: 'Cancelado',
  omitido: 'Omitido',
};

const INBOUND_STATUS_LABELS: Record<string, string> = {
  correlacionado: 'Correlacionado',
  revision: 'Revisión administrativa',
  procesado: 'Procesado',
  duplicado: 'Duplicado',
};

interface SettingsValue {
  key: string;
  value: unknown;
}

export default function OutboundPanel({ onOpenCompany }: { onOpenCompany?: (companyId: number) => void }) {
  const [tab, setTab] = useState<OutboundTab>('cola');
  const [messages, setMessages] = useState<OutboundMessageOut[]>([]);
  const [inbound, setInbound] = useState<InboundMessageOut[]>([]);
  const [suppression, setSuppression] = useState<SuppressionItem[]>([]);
  const [accounts, setAccounts] = useState<SenderAccountOut[]>([]);
  const [sending, setSending] = useState<{ batch: number[]; interval_minutes: number[]; window: string }>({
    batch: [8, 12],
    interval_minutes: [20, 40],
    window: '08:30-18:00',
  });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  async function load() {
    const [messageRows, suppressionRows, accountRows, sendingSetting, inboundRows] =
      await Promise.all([
        fetchAllPages<OutboundMessageOut>('/v1/admin/outbound', { auth: true }),
        fetchAllPages<SuppressionItem>('/v1/admin/suppression', { auth: true }),
        fetchAllPages<SenderAccountOut>('/v1/admin/sender-accounts', { auth: true }),
        apiGet<SettingsValue>('/v1/admin/settings/invitations.sending', { auth: true }),
        fetchAllPages<InboundMessageOut>('/v1/admin/inbound', { auth: true }),
      ]);
    setMessages(messageRows);
    setInbound(inboundRows);
    setSuppression(suppressionRows);
    setAccounts(accountRows);
    if (sendingSetting.value && typeof sendingSetting.value === 'object') {
      setSending((current) => ({ ...current, ...(sendingSetting.value as object) }));
    }
  }

  useEffect(() => {
    load().catch(() => setError('No se pudieron cargar los envíos.'));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function run(action: () => Promise<void>, failure: string) {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await action();
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : failure);
    } finally {
      setBusy(false);
    }
  }

  async function cancelMessage(id: number) {
    if (!await askConfirm('¿Cancelar este envío?')) return;
    await run(async () => {
      await apiPost(`/v1/admin/outbound/${id}/cancel`, undefined, { auth: true });
      await load();
      setNotice('Envío cancelado.');
    }, 'No se pudo cancelar el envío.');
  }

  async function addSuppression(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    await run(async () => {
      await apiPost(
        '/v1/admin/suppression',
        {
          kind: String(form.get('kind') ?? 'email'),
          value: String(form.get('value') ?? '').trim(),
          reason: String(form.get('reason') ?? '').trim() || null,
        },
        { auth: true },
      );
      event.currentTarget.reset();
      await load();
      setNotice('Registro agregado a la lista de exclusión.');
    }, 'No se pudo agregar a la lista de exclusión.');
  }

  async function removeSuppression(item: SuppressionItem) {
    if (!await askConfirm(`¿Quitar ${item.value} de la lista de exclusión?`)) return;
    await run(async () => {
      await apiDelete(`/v1/admin/suppression/${item.id}`, { auth: true });
      await load();
      setNotice('Registro retirado de la lista de exclusión.');
    }, 'No se pudo retirar el registro.');
  }

  async function saveCap(account: SenderAccountOut, event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const raw = String(form.get('daily_cap') ?? '').trim();
    await run(async () => {
      await apiPut(
        `/v1/admin/sender-accounts/${account.id}`,
        { daily_cap: raw === '' ? null : Number(raw) },
        { auth: true },
      );
      await load();
      setNotice('Tope diario actualizado.');
    }, 'No se pudo actualizar el tope diario.');
  }

  async function testAccount(account: SenderAccountOut) {
    await run(async () => {
      await apiPost(`/v1/admin/sender-accounts/${account.id}/test`, undefined, { auth: true });
      await load();
      setNotice('Correo de prueba en cola: sale con el próximo despacho.');
    }, 'No se pudo encolar el correo de prueba.');
  }

  async function resolveInbound(item: InboundMessageOut, event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const companyId = Number(form.get('company_id') ?? '') || null;
    const leadId = Number(form.get('lead_id') ?? '') || null;
    await run(async () => {
      await apiPost(
        `/v1/admin/inbound/${item.id}/resolve`,
        { company_id: companyId, lead_id: leadId },
        { auth: true },
      );
      await load();
      setNotice('Correo correlacionado manualmente.');
    }, 'No se pudo resolver el correo.');
  }

  async function saveInvitations(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    await run(async () => {
      await apiPut('/v1/admin/settings/invitations.sending', { value: sending }, { auth: true });
      setNotice('Configuración de invitaciones guardada.');
    }, 'No se pudo guardar la configuración de invitaciones.');
  }

  return (
    <section>
      <h1>Envíos</h1>
      {error && <p role="alert">{error}</p>}
      {notice && <p role="status">{notice}</p>}
      <nav className="panel-tabs" aria-label="Secciones de envíos">
        {(['cola', 'exclusion', 'cuentas', 'invitaciones', 'entrantes'] as OutboundTab[]).map((item) => (
          <button key={item} className={tab === item ? 'active' : ''} onClick={() => setTab(item)}>
            {item === 'cola'
              ? 'Cola'
              : item === 'exclusion'
                ? 'Exclusión'
                : item === 'cuentas'
                  ? 'Cuentas de envío'
                  : item === 'invitaciones'
                    ? 'Invitaciones'
                    : 'Respuestas entrantes'}
          </button>
        ))}
      </nav>

      {tab === 'cola' && (
        <div className="panel-list panel-outbound-list">
          {messages.map((message) => {
            const statusLabel = STATUS_LABELS[message.status] ?? message.status;
            const when = message.sent_at
              ? `Enviado ${formatDateTime(message.sent_at)}`
              : message.scheduled_at
                ? `Programado ${formatDateTime(message.scheduled_at)}`
                : 'Sin fecha';
            return (
              <article key={message.id} className={`panel-outbound-card status-${message.status}`}>
                <header className="panel-outbound-card-head">
                  <strong className="panel-outbound-subject">{message.subject}</strong>
                  <span className={`panel-outbound-badge status-${message.status}`}>{statusLabel}</span>
                </header>
                <div className="panel-outbound-card-body">
                  <p className="panel-outbound-meta">
                    <span className="panel-outbound-label">Para</span>
                    <span className="panel-outbound-value">{message.to_address}</span>
                  </p>
                  <p className="panel-outbound-meta">
                    <span className="panel-outbound-label">Tipo</span>
                    <span className="panel-outbound-value">{message.kind} · intentos {message.attempts}</span>
                  </p>
                  <p className="panel-outbound-meta">
                    <span className="panel-outbound-label">Fecha</span>
                    <span className="panel-outbound-value">{when}</span>
                  </p>
                  {message.error && (
                    <p className="panel-outbound-error" role="status">{message.error}</p>
                  )}
                </div>
                {message.status === 'en_cola' && (
                  <footer className="panel-outbound-card-actions">
                    <button
                      type="button"
                      className="btn btn-secondary"
                      disabled={busy}
                      onClick={() => cancelMessage(message.id)}
                    >
                      Cancelar envío
                    </button>
                  </footer>
                )}
              </article>
            );
          })}
          {messages.length === 0 && <p>No hay mensajes en la cola.</p>}
        </div>
      )}

      {tab === 'exclusion' && (
        <>
          <form className="panel-edit-form" onSubmit={addSuppression}>
            <h3>Agregar a la lista de exclusión</h3>
            <label>
              Tipo
              <select name="kind" defaultValue="email">
                <option value="email">Correo</option>
                <option value="dominio">Dominio</option>
                <option value="telefono">Teléfono</option>
              </select>
            </label>
            <label>
              Valor
              <input name="value" required maxLength={254} placeholder="ventas@empresa.com" />
            </label>
            <label>
              Motivo
              <input name="reason" maxLength={500} />
            </label>
            <button className="btn btn-primary" disabled={busy}>Agregar</button>
          </form>
                    <div className="panel-list panel-outbound-list">
            {suppression.map((item) => (
              <article key={item.id} className="panel-outbound-card">
                <header className="panel-outbound-card-head">
                  <strong className="panel-outbound-subject">{item.value}</strong>
                  <span className="panel-outbound-badge">{item.kind}</span>
                </header>
                <div className="panel-outbound-card-body">
                  {(item.reason || item.source) && (
                    <p className="panel-outbound-meta">
                      <span className="panel-outbound-label">Detalle</span>
                      <span className="panel-outbound-value">
                        {[item.reason, item.source].filter(Boolean).join(' · ')}
                      </span>
                    </p>
                  )}
                </div>
                <footer className="panel-outbound-card-actions">
                  <button
                    type="button"
                    className="is-danger btn btn-secondary"
                    disabled={busy}
                    onClick={() => removeSuppression(item)}
                  >
                    Quitar
                  </button>
                </footer>
              </article>
            ))}
            {suppression.length === 0 && <p>La lista de exclusión está vacía.</p>}
          </div>
        </>
      )}

      {tab === 'cuentas' && (
        <div className="panel-list panel-outbound-list">
          {accounts.map((account) => (
            <article key={account.id} className="panel-outbound-card">
              <header className="panel-outbound-card-head">
                <strong className="panel-outbound-subject">{account.email}</strong>
                <span className="panel-outbound-badge">{account.status}</span>
              </header>
              <div className="panel-outbound-card-body">
                <form className="panel-inline-form" onSubmit={(event) => saveCap(account, event)}>
                  <label>
                    Tope diario
                    <input name="daily_cap" type="number" min={0} defaultValue={account.daily_cap ?? ''} />
                  </label>
                  <button type="submit" className="btn btn-secondary" disabled={busy}>Guardar</button>
                </form>
              </div>
              <footer className="panel-outbound-card-actions">
                <button
                  type="button"
                  className="btn btn-primary"
                  disabled={busy}
                  onClick={() => testAccount(account)}
                >
                  Enviar correo de prueba
                </button>
              </footer>
            </article>
          ))}
          {accounts.length === 0 && <p>No hay cuentas de envío configuradas.</p>}
        </div>
      )}

      {tab === 'invitaciones' && (
        <form className="panel-edit-form" onSubmit={saveInvitations}>
          <p className="panel-hint">
            La invitación inicial se encola al confirmar una importación del administrador o aprobar
            las filas de un ejecutivo (DEC-10): texto plano, sin adjuntos. El reenvío posterior es
            solo una acción explícita autorizada. Los envíos respetan lote, intervalo, ventana,
            tope diario y lista de exclusión, y salen por n8n.
          </p>
          <label>
            Lote (mínimo–máximo)
            <input
              type="text"
              value={`${sending.batch[0] ?? 8}–${sending.batch[1] ?? 12}`}
              onChange={(event) => {
                const [low, high] = event.target.value.split(/[–-]/).map((item) => Number(item.trim()));
                setSending((current) => ({
                  ...current,
                  batch: [Number.isFinite(low) ? low : 8, Number.isFinite(high) ? high : 12],
                }));
              }}
            />
          </label>
          <label>
            Intervalo entre envíos (minutos)
            <input
              type="text"
              value={`${sending.interval_minutes[0] ?? 20}–${sending.interval_minutes[1] ?? 40}`}
              onChange={(event) => {
                const [low, high] = event.target.value.split(/[–-]/).map((item) => Number(item.trim()));
                setSending((current) => ({
                  ...current,
                  interval_minutes: [Number.isFinite(low) ? low : 20, Number.isFinite(high) ? high : 40],
                }));
              }}
            />
          </label>
          <label>
            Ventana de envío
            <input
              type="text"
              value={sending.window}
              onChange={(event) => setSending((current) => ({ ...current, window: event.target.value }))}
            />
          </label>
          <button className="btn btn-primary" disabled={busy}>Guardar configuración</button>
        </form>
      )}

      {tab === 'entrantes' && (
        <div className="panel-list panel-outbound-list">
          {inbound.map((item) => {
            const statusLabel = INBOUND_STATUS_LABELS[item.status] ?? item.status;
            const when = item.received_at ? formatDateTime(item.received_at) : 'Sin fecha';
            return (
              <article key={item.id} className={`panel-outbound-card status-${item.status}`}>
                <header className="panel-outbound-card-head">
                  <strong className="panel-outbound-subject">{item.subject || '(sin asunto)'}</strong>
                  <span className={`panel-outbound-badge status-${item.status}`}>{statusLabel}</span>
                </header>
                <div className="panel-outbound-card-body">
                  <p className="panel-outbound-meta">
                    <span className="panel-outbound-label">Remitente</span>
                    <span className="panel-outbound-value">{item.from_address}</span>
                  </p>
                  <p className="panel-outbound-meta">
                    <span className="panel-outbound-label">Empresa</span>
                    <span className="panel-outbound-value">
                      {item.company_name ?? '—'}
                      {item.executive_name ? ` · ${item.executive_name}` : ''}
                    </span>
                  </p>
                  <p className="panel-outbound-meta">
                    <span className="panel-outbound-label">Fecha</span>
                    <span className="panel-outbound-value">{when}</span>
                  </p>
                  {item.body_text && (
                    <p className="panel-outbound-meta">
                      <span className="panel-outbound-label">Transcripción</span>
                      <span className="panel-outbound-value">{item.body_text.slice(0, 280)}</span>
                    </p>
                  )}
                </div>
                <footer className="panel-outbound-card-actions">
                  {item.status === 'revision' && (
                    <form className="panel-inline-form" onSubmit={(event) => resolveInbound(item, event)}>
                      <label>
                        Empresa (id)
                        <input name="company_id" type="number" min={1} required />
                      </label>
                      <label>
                        Oportunidad (id, opcional)
                        <input name="lead_id" type="number" min={1} />
                      </label>
                      <button type="submit" className="btn btn-primary" disabled={busy}>Resolver</button>
                    </form>
                  )}
                  {item.company_id !== null && onOpenCompany && (
                    <button
                      type="button"
                      className="btn btn-secondary"
                      disabled={busy}
                      onClick={() => onOpenCompany(item.company_id as number)}
                    >
                      Abrir empresa
                    </button>
                  )}
                </footer>
              </article>
            );
          })}
          {inbound.length === 0 && <p>No hay respuestas entrantes.</p>}
        </div>
      )}
    </section>
  );
}
