/**
 * «Chat y FAQ» (solo administrador, `docs/03` §3.10): preguntas frecuentes,
 * asistente de IA (configuración y proveedores) y conversaciones del chat público.
 *
 * El asistente solo responde con la información aprobada por el backend
 * (`AGENTS.md` regla 3); aquí se administra esa configuración y se revisan las
 * conversaciones. «Convertir en lead» registra los datos que deja el
 * administrador y sigue el mismo alta que la solicitud pública (AF-01).
 */

import { useEffect, useState } from 'react';
import type { SubmitEvent } from 'react';
import { apiDelete, apiGet, apiPatch, apiPost, apiPut, ApiError, fetchAllPages } from '../lib/api';
import { formatDateTime } from '../lib/format';
import type {
  ChatConfig,
  ConversationOut,
  FaqItemOut,
  FaqTestResult,
  LlmProviderOut,
  LlmProviderTestResult,
  ToLeadIn,
} from '../lib/types';

type ChatPanelTab = 'faq' | 'asistente' | 'conversaciones';

const TABS: Array<{ id: ChatPanelTab; label: string }> = [
  { id: 'faq', label: 'Preguntas frecuentes' },
  { id: 'asistente', label: 'Asistente IA' },
  { id: 'conversaciones', label: 'Conversaciones' },
];

const EMPTY_FAQ: FaqItemOut = {
  id: 0,
  question: '',
  answer: '',
  keywords: [],
  language: 'es',
  active: true,
};

const PROVIDER_LABELS: Record<string, string> = {
  gemini: 'Gemini',
  groq: 'Groq',
  openrouter: 'OpenRouter',
};

const INTENT_LABELS: Record<string, string> = {
  faq: 'Pregunta frecuente',
  precios: 'Precios',
  paquetes: 'Paquetes',
  disponibilidad: 'Disponibilidad',
  evento: 'Evento',
  contacto: 'Contacto',
  otro: 'Otro',
};

export default function ChatFaqPanel() {
  const [tab, setTab] = useState<ChatPanelTab>('faq');
  const [faq, setFaq] = useState<FaqItemOut[]>([]);
  const [config, setConfig] = useState<ChatConfig | null>(null);
  const [providers, setProviders] = useState<LlmProviderOut[]>([]);
  const [conversations, setConversations] = useState<ConversationOut[]>([]);
  const [editing, setEditing] = useState<FaqItemOut | null>(null);
  const [testing, setTesting] = useState<FaqItemOut | null>(null);
  const [testQuestion, setTestQuestion] = useState('');
  const [testResult, setTestResult] = useState<FaqTestResult | null>(null);
  const [openConversation, setOpenConversation] = useState<ConversationOut | null>(null);
  const [converting, setConverting] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  async function load() {
    const [faqRows, chatConfig, providerRows, conversationRows] = await Promise.all([
      fetchAllPages<FaqItemOut>('/v1/admin/faq', { auth: true }),
      apiGet<ChatConfig>('/v1/admin/chat/config', { auth: true }),
      apiGet<{ items: LlmProviderOut[] }>('/v1/admin/llm/providers', { auth: true }),
      fetchAllPages<ConversationOut>('/v1/admin/conversations', { auth: true }),
    ]);
    setFaq(faqRows);
    setConfig(chatConfig);
    setProviders(providerRows.items);
    setConversations(conversationRows);
  }

  useEffect(() => {
    load().catch(() => setError('No se pudo cargar la configuración del chat.'));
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

  // ------------------------------------------------------------ Preguntas frecuentes

  async function saveFaq(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!editing) return;
    const form = new FormData(event.currentTarget);
    const body = {
      question: String(form.get('question') ?? '').trim(),
      answer: String(form.get('answer') ?? '').trim(),
      keywords: String(form.get('keywords') ?? '')
        .split(',')
        .map((word) => word.trim())
        .filter(Boolean),
      language: 'es',
      active: form.get('active') === 'on',
    };
    await run(async () => {
      if (editing.id === 0) await apiPost('/v1/admin/faq', body, { auth: true });
      else await apiPatch(`/v1/admin/faq/${editing.id}`, body, { auth: true });
      setEditing(null);
      setNotice('Pregunta frecuente guardada.');
      await load();
    }, 'No se pudo guardar la pregunta frecuente.');
  }

  async function removeFaq(item: FaqItemOut) {
    if (!window.confirm(`¿Eliminar «${item.question}»?`)) return;
    await run(async () => {
      await apiDelete(`/v1/admin/faq/${item.id}`, { auth: true });
      setNotice('Pregunta frecuente eliminada.');
      await load();
    }, 'No se pudo eliminar la pregunta frecuente.');
  }

  async function runFaqTest(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!testing) return;
    await run(async () => {
      const result = await apiPost<FaqTestResult>(
        `/v1/admin/faq/${testing.id}/test`,
        { question: testQuestion.trim() },
        { auth: true },
      );
      setTestResult(result);
    }, 'No se pudo probar la pregunta frecuente.');
  }

  // ------------------------------------------------------------ Asistente IA

  async function saveConfig(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!config) return;
    const form = new FormData(event.currentTarget);
    const list = (name: string) =>
      String(form.get(name) ?? '')
        .split(',')
        .map((word) => word.trim())
        .filter(Boolean);
    const payload: ChatConfig = {
      habilitado: form.get('habilitado') === 'on',
      prompt: String(form.get('prompt') ?? ''),
      reglas: {
        tono: String(form.get('tono') ?? ''),
        temas_permitidos: list('temas_permitidos'),
        temas_prohibidos: list('temas_prohibidos'),
        datos_nunca_revela: list('datos_nunca_revela'),
      },
      limites: {
        max_caracteres: Number(form.get('max_caracteres') ?? 500),
        mensajes_por_ip: Number(form.get('mensajes_por_ip') ?? 20),
        ventana_minutos: Number(form.get('ventana_minutos') ?? 10),
      },
      mensaje_sin_ia: String(form.get('mensaje_sin_ia') ?? ''),
    };
    await run(async () => {
      setConfig(await apiPut<ChatConfig>('/v1/admin/chat/config', payload, { auth: true }));
      setNotice('Configuración del asistente guardada.');
    }, 'No se pudo guardar la configuración del asistente.');
  }

  async function saveProviders() {
    await run(async () => {
      const response = await apiPut<{ items: LlmProviderOut[] }>(
        '/v1/admin/llm/providers',
        {
          providers: providers.map((provider) => ({
            name: provider.name,
            enabled: provider.enabled,
            priority: provider.priority,
            models: provider.models,
          })),
        },
        { auth: true },
      );
      setProviders(response.items);
      setNotice('Proveedores de IA guardados.');
    }, 'No se pudieron guardar los proveedores.');
  }

  async function testProvider(provider: LlmProviderOut) {
    await run(async () => {
      const result = await apiPost<LlmProviderTestResult>(
        `/v1/admin/llm/providers/${provider.id}/test`,
        undefined,
        { auth: true },
      );
      setNotice(
        result.ok
          ? `${PROVIDER_LABELS[provider.name]} respondió: ${result.detail}`
          : `${PROVIDER_LABELS[provider.name]} no respondió (${result.detail}).`,
      );
    }, 'No se pudo probar la conexión del proveedor.');
  }

  // ------------------------------------------------------------ Conversaciones

  async function openTranscript(conversation: ConversationOut) {
    await run(async () => {
      const detail = await apiGet<ConversationOut>(`/v1/admin/conversations/${conversation.id}`, {
        auth: true,
      });
      setOpenConversation(detail);
    }, 'No se pudo abrir la conversación.');
  }

  async function convertToLead(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!openConversation) return;
    const form = new FormData(event.currentTarget);
    const payload: ToLeadIn = {
      empresa: String(form.get('empresa') ?? '').trim(),
      correo: String(form.get('correo') ?? '').trim(),
      rubro: String(form.get('rubro') ?? '').trim(),
      pais: String(form.get('pais') ?? 'Bolivia'),
      whatsapp: String(form.get('whatsapp') ?? '').trim(),
    };
    setConverting(true);
    await run(async () => {
      await apiPost(`/v1/admin/conversations/${openConversation.id}/to-lead`, payload, { auth: true });
      setOpenConversation(null);
      setNotice('Conversión registrada: la conversación quedó vinculada a la nueva oportunidad.');
      await load();
    }, 'No se pudo convertir la conversación.');
    setConverting(false);
  }

  return (
    <section>
      <h1>Chat y FAQ</h1>
      {error && <p role="alert">{error}</p>}
      {notice && <p role="status">{notice}</p>}

      <div className="panel-toolbar">
        {TABS.map((item) => (
          <button
            key={item.id}
            className={tab === item.id ? 'btn btn-primary' : 'btn btn-secondary'}
            onClick={() => setTab(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>

      {tab === 'faq' && (
        <>
          <div className="panel-toolbar">
            <button className="btn btn-primary" onClick={() => setEditing({ ...EMPTY_FAQ })}>
              Nueva
            </button>
          </div>
          <div className="panel-chat-rows">
            {faq.map((item) => (
              <div key={item.id} className="panel-faq-row">
                <button
                  type="button"
                  className="panel-list-row-main"
                  onClick={() => setEditing({ ...item })}
                >
                  <strong>{item.question}</strong>
                  <span>{item.keywords.length ? item.keywords.join(' · ') : 'sin palabras clave'}</span>
                  <span>{item.active ? 'Activa' : 'Inactiva'}</span>
                </button>
                <button type="button" onClick={() => { setTesting(item); setTestResult(null); setTestQuestion(''); }}>
                  Probar
                </button>
                <button type="button" onClick={() => void removeFaq(item)}>
                  Eliminar
                </button>
              </div>
            ))}
            {faq.length === 0 && <p>Sin preguntas frecuentes cargadas.</p>}
          </div>
        </>
      )}

      {tab === 'asistente' && config && (
        <>
          <form className="panel-edit-form" onSubmit={saveConfig}>
            <label className="panel-check">
              <input type="checkbox" name="habilitado" defaultChecked={config.habilitado} />
              Asistente IA habilitado
            </label>
            <label>
              Instrucciones adicionales
              <textarea name="prompt" rows={3} defaultValue={config.prompt} />
            </label>
            <label>
              Tono
              <input name="tono" defaultValue={config.reglas.tono} />
            </label>
            <label>
              Temas permitidos (separados por coma)
              <input name="temas_permitidos" defaultValue={config.reglas.temas_permitidos.join(', ')} />
            </label>
            <label>
              Temas prohibidos (separados por coma)
              <input name="temas_prohibidos" defaultValue={config.reglas.temas_prohibidos.join(', ')} />
            </label>
            <label>
              Datos que nunca revela (separados por coma)
              <input
                name="datos_nunca_revela"
                defaultValue={config.reglas.datos_nunca_revela.join(', ')}
              />
            </label>
            <label>
              Mensaje cuando no hay IA
              <textarea name="mensaje_sin_ia" rows={2} defaultValue={config.mensaje_sin_ia} />
            </label>
            <fieldset>
              <legend>Límites</legend>
              <label>
                Caracteres por mensaje
                <input
                  type="number"
                  name="max_caracteres"
                  min={50}
                  max={2000}
                  defaultValue={config.limites.max_caracteres}
                />
              </label>
              <label>
                Mensajes por IP
                <input
                  type="number"
                  name="mensajes_por_ip"
                  min={1}
                  max={200}
                  defaultValue={config.limites.mensajes_por_ip}
                />
              </label>
              <label>
                Ventana (minutos)
                <input
                  type="number"
                  name="ventana_minutos"
                  min={1}
                  max={240}
                  defaultValue={config.limites.ventana_minutos}
                />
              </label>
            </fieldset>
            <button className="btn btn-primary" disabled={busy}>
              {busy ? 'Guardando…' : 'Guardar configuración'}
            </button>
          </form>

          <h2>Proveedores de IA</h2>
          <div className="panel-chat-rows">
            {providers.map((provider) => (
              <div key={provider.id} className="panel-provider-row">
                <strong>{PROVIDER_LABELS[provider.name] ?? provider.name}</strong>
                <label className="panel-check">
                  <input
                    type="checkbox"
                    checked={provider.enabled}
                    onChange={(event) =>
                      setProviders((current) =>
                        current.map((row) =>
                          row.id === provider.id ? { ...row, enabled: event.target.checked } : row,
                        ),
                      )
                    }
                  />
                  Habilitado
                </label>
                <label>
                  Orden
                  <input
                    type="number"
                    min={0}
                    max={99}
                    value={provider.priority}
                    onChange={(event) =>
                      setProviders((current) =>
                        current.map((row) =>
                          row.id === provider.id
                            ? { ...row, priority: Number(event.target.value) }
                            : row,
                        ),
                      )
                    }
                  />
                </label>
                <label>
                  Modelo del chat
                  <input
                    value={provider.models.chat ?? ''}
                    placeholder="sin configurar"
                    onChange={(event) =>
                      setProviders((current) =>
                        current.map((row) =>
                          row.id === provider.id
                            ? { ...row, models: { ...row.models, chat: event.target.value } }
                            : row,
                        ),
                      )
                    }
                  />
                </label>
                <span>
                  {provider.has_key ? 'Clave cargada' : 'Sin clave'} · {provider.status ?? '—'}
                  {provider.paused_until ? ` · pausado hasta ${formatDateTime(provider.paused_until)}` : ''}
                </span>
                <button type="button" disabled={busy} onClick={() => void testProvider(provider)}>
                  Probar conexión
                </button>
              </div>
            ))}
          </div>
          <div className="panel-toolbar">
            <button className="btn btn-primary" disabled={busy} onClick={() => void saveProviders()}>
              {busy ? 'Guardando…' : 'Guardar proveedores'}
            </button>
          </div>
        </>
      )}

      {tab === 'conversaciones' && (
        <div className="panel-list">
          {conversations.map((conversation) => (
            <button
              key={conversation.id}
              type="button"
              onClick={() => void openTranscript(conversation)}
            >
              <strong>{conversation.created_at ? formatDateTime(conversation.created_at) : `#${conversation.id}`}</strong>
              <span>{INTENT_LABELS[conversation.intent ?? ''] ?? conversation.intent ?? '—'}</span>
              <span>
                {conversation.status === 'derivada' ? 'Derivada' : conversation.status === 'cerrada' ? 'Cerrada' : 'Abierta'}
                {conversation.lead_code ? ` · ${conversation.lead_code}` : ''} · {conversation.mensajes} mensajes
              </span>
            </button>
          ))}
          {conversations.length === 0 && <p>Sin conversaciones registradas.</p>}
        </div>
      )}

      {editing && (
        <section className="panel-modal" role="dialog" aria-modal="true">
          <form className="panel-edit-form" onSubmit={saveFaq}>
            <span className="section-tag">Chat y FAQ</span>
            <h2>{editing.id === 0 ? 'Nueva pregunta frecuente' : 'Editar pregunta frecuente'}</h2>
            <label>
              Pregunta
              <input name="question" required minLength={2} maxLength={300} defaultValue={editing.question} />
            </label>
            <label>
              Respuesta
              <textarea name="answer" required rows={5} maxLength={4000} defaultValue={editing.answer} />
            </label>
            <label>
              Palabras clave (separadas por coma)
              <input name="keywords" defaultValue={editing.keywords.join(', ')} />
            </label>
            <label className="panel-check">
              <input type="checkbox" name="active" defaultChecked={editing.active} />
              Activa
            </label>
            <div className="panel-toolbar">
              <button className="btn btn-primary" disabled={busy}>
                {busy ? 'Guardando…' : 'Guardar'}
              </button>
              <button type="button" className="btn btn-secondary" onClick={() => setEditing(null)}>
                Cancelar
              </button>
            </div>
          </form>
        </section>
      )}

      {testing && (
        <section className="panel-modal" role="dialog" aria-modal="true">
          <form className="panel-edit-form" onSubmit={runFaqTest}>
            <span className="section-tag">Probar</span>
            <h2>{testing.question}</h2>
            <label>
              Pregunta del visitante
              <input
                value={testQuestion}
                onChange={(event) => setTestQuestion(event.target.value)}
                minLength={2}
                maxLength={300}
                required
              />
            </label>
            <div className="panel-toolbar">
              <button className="btn btn-primary" disabled={busy}>
                {busy ? 'Probando…' : 'Probar'}
              </button>
              <button type="button" className="btn btn-secondary" onClick={() => setTesting(null)}>
                Cerrar
              </button>
            </div>
            {testResult && (
              <p role="status">
                {testResult.matched
                  ? 'Esta entrada resuelve la pregunta.'
                  : testResult.best
                    ? `La pregunta la resuelve otra entrada: «${testResult.best.question}».`
                    : 'Ninguna entrada resuelve la pregunta; la tomará el asistente de IA.'}
              </p>
            )}
          </form>
        </section>
      )}

      {openConversation && (
        <section className="panel-modal" role="dialog" aria-modal="true">
          <div className="panel-edit-form">
            <span className="section-tag">Conversación #{openConversation.id}</span>
            <h2>
              {openConversation.created_at
                ? formatDateTime(openConversation.created_at)
                : 'Transcripción'}
            </h2>
            <div className="chat-transcript">
              {(openConversation.messages ?? []).map((message) => (
                <p key={message.id} className={`chat-line chat-line-${message.role}`}>
                  {message.content}
                </p>
              ))}
              {(openConversation.messages ?? []).length === 0 && (
                <p>Sin mensajes registrados.</p>
              )}
            </div>

            {openConversation.lead_id ? (
              <p role="status">Vinculada a la oportunidad {openConversation.lead_code ?? openConversation.lead_id}.</p>
            ) : (
              <form className="panel-edit-form" onSubmit={convertToLead}>
                <h3>Convertir en lead</h3>
                <label>
                  Empresa
                  <input name="empresa" required minLength={2} maxLength={150} />
                </label>
                <label>
                  Correo
                  <input name="correo" type="email" required />
                </label>
                <label>
                  Rubro
                  <input name="rubro" required maxLength={80} />
                </label>
                <label>
                  País
                  <select name="pais" defaultValue="Bolivia">
                    <option>Bolivia</option>
                    <option>Perú</option>
                    <option>Brasil</option>
                    <option>Argentina</option>
                    <option>Otro</option>
                  </select>
                </label>
                <label>
                  WhatsApp (con prefijo internacional)
                  <input name="whatsapp" required placeholder="+591…" />
                </label>
                <div className="panel-toolbar">
                  <button className="btn btn-primary" disabled={busy || converting}>
                    {converting ? 'Convirtiendo…' : 'Convertir en lead'}
                  </button>
                </div>
              </form>
            )}

            <div className="panel-toolbar">
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => {
                  setOpenConversation(null);
                  void load();
                }}
              >
                Cerrar
              </button>
            </div>
          </div>
        </section>
      )}
    </section>
  );
}
