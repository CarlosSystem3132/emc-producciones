/**
 * Chat flotante del sitio público (`docs/03` §1.4).
 *
 * Burbuja que abre y minimiza, bienvenida, caja de texto de 500 caracteres,
 * sugerencias rápidas, «Déjanos tus datos» (abre el formulario flotante único),
 * «Nueva conversación» y el aviso de preguntas frecuentes. **Responde solo desde
 * las preguntas frecuentes, sin IA** (`docs/01` §3, `docs/04` §7). La sesión es
 * anónima: el identificador vive en `sessionStorage` y «Nueva conversación»
 * genera otro.
 */

import { useEffect, useRef, useState } from 'react';
import type { SubmitEvent } from 'react';
import { apiPost, ApiError } from '../lib/api';
import { openRequestForm } from '../lib/publicState';
import type { ChatAction, ChatReplyOut } from '../lib/types';

const text = {
  welcome:
    'Hola, ¿en qué le puedo ayudar con la Expo Inmobiliaria y Construcción El Alto 2027?',
  placeholder: 'Escriba su consulta…',
  send: 'Enviar',
  newChat: 'Nueva conversación',
  leaveData: 'Déjanos tus datos',
  notice: 'Respuestas de preguntas frecuentes; la información final la confirma un ejecutivo',
  maxChars: 500,
};

const SESSION_KEY = 'emc_chat_session';
const CONVERSATION_KEY = 'emc_chat_conversation';

interface ChatLine {
  role: 'usuario' | 'asistente';
  content: string;
}

function newSessionId(): string {
  try {
    return crypto.randomUUID();
  } catch {
    return `s-${Date.now()}-${Math.random().toString(36).slice(2, 12)}`;
  }
}

function storedSessionId(): string {
  try {
    return window.sessionStorage.getItem(SESSION_KEY) ?? newSessionId();
  } catch {
    return newSessionId();
  }
}

/** Conversación guardada por el backend para vincularla al lead (AF-06). */
function storedConversationId(): number | undefined {
  try {
    const raw = window.sessionStorage.getItem(CONVERSATION_KEY);
    return raw ? Number(raw) || undefined : undefined;
  } catch {
    return undefined;
  }
}

function rememberConversationId(id: number | undefined): void {
  try {
    if (id) window.sessionStorage.setItem(CONVERSATION_KEY, String(id));
    else window.sessionStorage.removeItem(CONVERSATION_KEY);
  } catch {
    /* Sin sessionStorage el vínculo dura lo que la sesión de la pestaña. */
  }
}

/** Lleva al visitante a la sección que responde a la acción del chat. */
function applyAction(action: ChatAction, conversationId?: number): void {
  if (action === 'abrir_formulario' || action === 'hablar_ejecutivo') {
    // `docs/05` §1.3: al dejar los datos se vincula el chat al lead.
    openRequestForm({ source: 'chat', conversationId });
    return;
  }
  const target = action === 'ver_plano' ? 'plano' : action === 'ver_paquetes' ? 'paquetes' : null;
  if (target) document.getElementById(target)?.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

export default function ChatWidget() {
  const [open, setOpen] = useState(false);
  const [sessionId, setSessionId] = useState<string>(storedSessionId);
  const [conversationId, setConversationId] = useState<number | undefined>(storedConversationId);
  const [lines, setLines] = useState<ChatLine[]>([{ role: 'asistente', content: text.welcome }]);
  const [suggestions, setSuggestions] = useState<string[]>([
    'Precios',
    'Paquetes',
    'Ver plano',
    'Hablar con un ejecutivo',
  ]);
  const [draft, setDraft] = useState('');
  const [pending, setPending] = useState(false);
  const [error, setError] = useState('');
  const transcript = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    const node = transcript.current;
    if (node) node.scrollTop = node.scrollHeight;
  }, [lines, open]);

  function resetConversation(): void {
    const nextId = newSessionId();
    try {
      window.sessionStorage.setItem(SESSION_KEY, nextId);
    } catch {
      /* El chat sigue funcionando si el navegador deshabilita sessionStorage. */
    }
    setSessionId(nextId);
    setConversationId(undefined);
    rememberConversationId(undefined);
    setLines([{ role: 'asistente', content: text.welcome }]);
    setError('');
    setDraft('');
    setSuggestions(['Precios', 'Paquetes', 'Ver plano', 'Hablar con un ejecutivo']);
  }

  async function send(message: string): Promise<void> {
    const clean = message.trim();
    if (!clean || pending) return;
    setError('');
    setDraft('');
    setLines((current) => [...current, { role: 'usuario', content: clean }]);
    setPending(true);
    try {
      const reply = await apiPost<ChatReplyOut>('/v1/public/chat', {
        session_id: sessionId,
        message: clean.slice(0, text.maxChars),
      });
      if (reply.conversation_id) {
        setConversationId(reply.conversation_id);
        rememberConversationId(reply.conversation_id);
      }
      setLines((current) => [...current, { role: 'asistente', content: reply.respuesta }]);
      setSuggestions(reply.sugerencias?.length ? reply.sugerencias : suggestions);
      applyAction(reply.accion_ui, reply.conversation_id ?? conversationId);
    } catch (reason) {
      setLines((current) => [
        ...current,
        {
          role: 'asistente',
          content:
            reason instanceof ApiError && reason.code === 'rate_limited'
              ? 'Recibimos demasiados mensajes. Espere unos minutos e inténtelo de nuevo.'
              : 'No pudimos responder en este momento. Puede dejar sus datos y un ejecutivo le contactará.',
        },
      ]);
      setError(reason instanceof ApiError ? reason.translation.message : 'Error de conexión.');
    } finally {
      setPending(false);
    }
  }

  function submit(event: SubmitEvent<HTMLFormElement>): void {
    event.preventDefault();
    void send(draft);
  }

  return (
    <div className={`chat-widget${open ? ' is-open' : ''}`}>
      {open && (
        <section className="chat-panel" role="dialog" aria-label="Chat de preguntas frecuentes EMC">
          <header className="chat-head">
            <div>
              <strong>Chat de EMC</strong>
              <span>EMC Producciones</span>
            </div>
            <button type="button" className="chat-icon-btn" onClick={resetConversation}>
              {text.newChat}
            </button>
            <button
              type="button"
              className="chat-icon-btn"
              aria-label="Minimizar chat"
              onClick={() => setOpen(false)}
            >
              ×
            </button>
          </header>

          <div className="chat-transcript" role="log" aria-live="polite" ref={transcript}>
            {lines.map((line, index) => (
              <p key={index} className={`chat-line chat-line-${line.role}`}>
                {line.content}
              </p>
            ))}
            {pending && <p className="chat-line chat-line-asistente chat-typing">Escribiendo…</p>}
          </div>

          <div className="chat-suggestions">
            {suggestions.map((suggestion) => (
              <button key={suggestion} type="button" onClick={() => void send(suggestion)}>
                {suggestion}
              </button>
            ))}
            <button type="button" className="chat-leave-data" onClick={() => openRequestForm({ source: 'chat', conversationId })}>
              {text.leaveData}
            </button>
          </div>

          <form className="chat-composer" onSubmit={submit}>
            <label className="chat-sr-only" htmlFor="chat-message">
              {text.placeholder}
            </label>
            <textarea
              id="chat-message"
              value={draft}
              maxLength={text.maxChars}
              rows={2}
              placeholder={text.placeholder}
              onChange={(event) => setDraft(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === 'Enter' && !event.shiftKey) {
                  event.preventDefault();
                  void send(draft);
                }
              }}
            />
            <button className="btn btn-primary" type="submit" disabled={pending || !draft.trim()}>
              {text.send}
            </button>
          </form>

          <p className="chat-notice">{text.notice}</p>
          {error && <p className="chat-error" role="alert">{error}</p>}
        </section>
      )}

      <button
        type="button"
        className="chat-fab"
        aria-expanded={open}
        aria-label={open ? 'Cerrar chat' : 'Abrir chat de consultas'}
        onClick={() => setOpen((value) => !value)}
      >
        {open ? '×' : '💬'}
      </button>
    </div>
  );
}
