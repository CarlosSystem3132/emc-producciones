import { useEffect, useRef, useState } from 'react';
import type { FormEvent } from 'react';
import { apiGet, apiPost, ApiError, apiUrl } from '../lib/api';
import {
  clearSelection,
  getSelection,
  OPEN_REQUEST_FORM_EVENT,
  type OpenRequestFormDetail,
  refreshStands,
  selectionTotalsByCurrency,
  subscribeSelection,
} from '../lib/publicState';
import type { PublicEvent, PublicRequestIn, PublicRequestOut } from '../lib/types';
import { countdownTo } from '../lib/format';

const text = {
  title: 'Solicitar información',
  company: 'Nombre de la empresa',
  email: 'Correo electrónico',
  sector: 'Rubro',
  country: 'País',
  whatsapp: 'WhatsApp con prefijo internacional',
  privacy: 'Información sobre el tratamiento de datos',
  submit: 'Enviar solicitud',
  close: 'Cerrar',
  loading: 'Enviando…',
  success: 'Solicitud registrada',
  warning: 'Esta solicitud está sujeta a validación y no constituye una venta confirmada.',
};

export default function PublicRequestModal() {
  const [open, setOpen] = useState(false);
  const [pending, setPending] = useState(false);
  const [message, setMessage] = useState('');
  const [result, setResult] = useState<PublicRequestOut | null>(null);
  const [rubros, setRubros] = useState<string[]>([]);
  const [turnstileToken, setTurnstileToken] = useState('');
  /** Origen del lead (`docs/04` §1.3): `web`, `whatsapp` o `chat` (AF-01). */
  const [origin, setOrigin] = useState<'web' | 'whatsapp' | 'chat'>('web');
  /** Conversación del chat que abre el formulario (AF-06: se vincula al lead). */
  const [conversationId, setConversationId] = useState<number | undefined>();
  /** Un stand fue tomado por otro cliente: hay que volver al plano (`docs/03` §1.2). */
  const [standConflict, setStandConflict] = useState(false);
  /** `legal.texts.aviso_datos` del panel (`docs/03` §1.2 y §3.12). */
  const [avisoDatos, setAvisoDatos] = useState('');
  /** Recuperación de la constancia por código (`docs/05` §1.1). */
  const [recoverOpen, setRecoverOpen] = useState(false);
  const [recoverPending, setRecoverPending] = useState(false);
  const [recoverMessage, setRecoverMessage] = useState('');
  const turnstileId = useRef<string | null>(null);
  const [, setSelectionVersion] = useState(0);
  const [now, setNow] = useState(() => Date.now());

  // Cuenta regresiva del bloqueo (`docs/03` §1.3).
  useEffect(() => {
    if (!result?.expires_at) return undefined;
    setNow(Date.now());
    const timer = window.setInterval(() => setNow(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [result?.expires_at]);

  useEffect(() => {
    const show = (event: Event) => {
      const detail = (event as CustomEvent<OpenRequestFormDetail>).detail ?? {};
      setOrigin(detail.source === 'whatsapp' ? 'whatsapp' : detail.source === 'chat' ? 'chat' : 'web');
      setConversationId(detail.conversationId);
      setStandConflict(false);
      setMessage('');
      setResult(null);
      setOpen(true);
    };
    window.addEventListener(OPEN_REQUEST_FORM_EVENT, show);
    return () => window.removeEventListener(OPEN_REQUEST_FORM_EVENT, show);
  }, []);

  useEffect(() => subscribeSelection(() => setSelectionVersion((v) => v + 1)), []);

  useEffect(() => {
    let active = true;
    apiGet<{ items: { id: number; name: string }[] }>('/v1/public/rubros')
      .then((response) => { if (active) setRubros(response.items.map((item) => item.name)); })
      .catch(() => { if (active) setRubros([]); });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    let active = true;
    apiGet<PublicEvent>('/v1/public/event')
      .then((event) => { if (active) setAvisoDatos(event.aviso_datos ?? ''); })
      .catch(() => { /* Sin aviso configurado el formulario sigue funcionando. */ });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    const siteKey = import.meta.env.PUBLIC_TURNSTILE_SITE_KEY as string | undefined;
    if (!open || !siteKey) return;
    type TurnstileApi = { render: (container: string, options: { sitekey: string; callback: (token: string) => void; 'expired-callback': () => void }) => string; remove: (id: string) => void };
    const win = window as Window & { turnstile?: TurnstileApi };
    let timer = 0;
    const render = () => {
      if (win.turnstile && !turnstileId.current) {
        turnstileId.current = win.turnstile.render('#turnstile-widget', {
          sitekey: siteKey,
          callback: setTurnstileToken,
          'expired-callback': () => setTurnstileToken(''),
        });
      }
    };
    if (!win.turnstile && !document.querySelector('script[data-turnstile]')) {
      const script = document.createElement('script');
      script.src = 'https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit';
      script.async = true;
      script.defer = true;
      script.dataset.turnstile = 'true';
      script.onload = render;
      document.head.append(script);
    }
    timer = window.setInterval(render, 150);
    return () => {
      window.clearInterval(timer);
      if (turnstileId.current && win.turnstile) win.turnstile.remove(turnstileId.current);
      turnstileId.current = null;
      setTurnstileToken('');
    };
  }, [open]);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setPending(true);
    setMessage('');
    const form = new FormData(event.currentTarget);
    const payload: PublicRequestIn = {
      empresa: String(form.get('empresa') ?? '').trim(),
      correo: String(form.get('correo') ?? '').trim().toLowerCase(),
      rubro: String(form.get('rubro') ?? ''),
      pais: String(form.get('pais') ?? ''),
      whatsapp: String(form.get('whatsapp') ?? '').trim(),
      web: String(form.get('web') ?? ''),
      turnstile_token: turnstileToken || undefined,
      stands: getSelection().map(({ stand, packageId }) => ({ stand_id: stand.id, package_id: packageId })),
      origin,
      conversation_id: origin === 'chat' ? conversationId : undefined,
    };
    try {
      const response = await apiPost<PublicRequestOut>('/v1/public/requests', payload, {
        idempotencyKey: crypto.randomUUID(),
      });
      setResult(response);
      clearSelection();
      // `docs/03` §1.3: sin stands (botón de WhatsApp o chat) se abre WhatsApp
      // automáticamente y el botón queda como respaldo.
      if (origin !== 'web' && !payload.stands?.length && response.whatsapp_url) {
        window.open(response.whatsapp_url, '_blank', 'noopener,noreferrer');
      }
    } catch (error) {
      if (error instanceof ApiError && error.status === 409) setStandConflict(true);
      setMessage(error instanceof ApiError ? error.translation.message : 'No se pudo enviar. Intente nuevamente.');
    } finally {
      setPending(false);
    }
  }

  /** `docs/05` §1.1: si se cerró la página, la constancia se descarga con el código. */
  async function recover(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setRecoverPending(true);
    setRecoverMessage('');
    const form = new FormData(event.currentTarget);
    const code = String(form.get('codigo') ?? '').trim().toUpperCase();
    const correo = String(form.get('correo') ?? '').trim();
    try {
      const response = await apiPost<{ constancia_url: string }>(
        `/v1/public/requests/${encodeURIComponent(code)}/constancia-link`,
        { correo },
      );
      window.location.href = apiUrl(response.constancia_url);
    } catch (error) {
      // No se revela si el código existe: la respuesta es la misma si el correo no coincide.
      setRecoverMessage(
        error instanceof ApiError && error.status === 404
          ? 'No encontramos una solicitud con ese código y correo.'
          : 'No se pudo recuperar la constancia. Intente nuevamente.',
      );
    } finally {
      setRecoverPending(false);
    }
  }

  if (!open) return null;

  return (
    <div className="public-request-backdrop" role="presentation" onMouseDown={(event) => {
      if (event.target === event.currentTarget && !pending) setOpen(false);
    }}>
      <section className="public-request-modal" role="dialog" aria-modal="true" aria-labelledby="request-title">
        <button className="public-request-close" type="button" onClick={() => setOpen(false)} aria-label={text.close}>×</button>
        {result ? (
          <div className="public-request-success">
            <h2>{text.success}</h2>
            <p>Referencia: <strong>{result.code}</strong></p>
            {result.expires_at && (
              <p>
                El bloqueo vence en{' '}
                <strong aria-live="polite">{countdownTo(result.expires_at, now).text}</strong>
                {' '}({new Date(result.expires_at).toLocaleString('es-BO')})
              </p>
            )}
            {result.executive?.full_name && (
              <div className="request-executive">
                <strong>Su ejecutivo de cuentas</strong>
                <p>{result.executive.full_name}{result.executive.job_title ? ` · ${result.executive.job_title}` : ''}</p>
                {result.executive.whatsapp_e164 && <p>WhatsApp: {result.executive.whatsapp_e164}</p>}
                {result.executive.public_email && <p>Correo: {result.executive.public_email}</p>}
              </div>
            )}
            {result.constancia_url && <a className="btn btn-primary" href={apiUrl(result.constancia_url)}>Descargar constancia PDF</a>}
            {result.whatsapp_url && (
              <a className="btn btn-outline" href={result.whatsapp_url} target="_blank" rel="noreferrer">
                {result.expires_at ? 'Escribir a mi ejecutivo por WhatsApp' : 'Abrir WhatsApp'}
              </a>
            )}
            <p>{text.warning}</p>
            <button className="btn btn-outline" type="button" onClick={() => setOpen(false)}>Cerrar</button>
          </div>
        ) : (
          <>
            <h2 id="request-title">{text.title}</h2>
            {getSelection().length > 0 && <div className="request-selection">
              <strong>Detalle de su solicitud</strong>
              <ul>{getSelection().map((item) => <li key={item.stand.id}>{item.stand.code} · {item.packageName} · {item.currency} {item.price.toLocaleString('es-BO')}</li>)}</ul>
              {Object.entries(selectionTotalsByCurrency()).map(([currency, total]) => <p key={currency}>Total referencial: {currency} {total.toLocaleString('es-BO')}</p>)}
            </div>}
            <form onSubmit={submit} className="public-request-form">
              <label>{text.company}<input name="empresa" minLength={2} maxLength={150} required /></label>
              <label>{text.email}<input name="correo" type="email" required /></label>
              <label>{text.sector}<select name="rubro" required defaultValue=""><option value="" disabled>Seleccione un rubro</option>{rubros.map((rubro) => <option key={rubro}>{rubro}</option>)}<option>Otro</option></select></label>
              <label>{text.country}<select name="pais" required defaultValue="Bolivia"><option>Bolivia</option><option>Perú</option><option>Brasil</option><option>Argentina</option><option>Otro</option></select></label>
              <label>{text.whatsapp}<input name="whatsapp" type="tel" inputMode="tel" pattern="^\+[1-9][0-9]{7,14}$" maxLength={16} placeholder="+591…" aria-describedby="request-whatsapp-help" required /><small id="request-whatsapp-help">Usa +, el código de país y el número, por ejemplo +591…</small></label>
              <label className="request-honeypot" aria-hidden="true">Sitio web<input name="web" tabIndex={-1} autoComplete="off" /></label>
              {import.meta.env.PUBLIC_TURNSTILE_SITE_KEY && <div id="turnstile-widget" />}
              {message && <p role="alert" className="request-error">{message}</p>}
              <button className="btn btn-primary" type="submit" disabled={pending}>{pending ? text.loading : text.submit}</button>
              {/* `docs/03` §1.2: debajo del botón, aviso con enlace al tratamiento de datos. */}
              <p className="request-privacy">
                {avisoDatos && <>{avisoDatos} </>}
                {import.meta.env.PUBLIC_PRIVACY_URL && <a href={import.meta.env.PUBLIC_PRIVACY_URL}>{text.privacy}</a>}
              </p>
              {standConflict && (
                <button
                  className="btn btn-outline"
                  type="button"
                  onClick={() => {
                    // `docs/03` §1.2: el 409 vuelve al plano con la disponibilidad real.
                    refreshStands();
                    setOpen(false);
                    document.getElementById('plano')?.scrollIntoView({ behavior: 'smooth', block: 'start' });
                  }}
                >
                  Volver al plano
                </button>
              )}
            </form>

            {recoverOpen ? (
              <form className="public-request-recover" onSubmit={recover}>
                <label>Código de solicitud<input name="codigo" placeholder="EMC-00123" pattern="[Ee][Mm][Cc]-[0-9]{5}" required /></label>
                <label>Correo con el que solicitó<input name="correo" type="email" required /></label>
                {recoverMessage && <p role="alert" className="request-error">{recoverMessage}</p>}
                <button className="btn btn-primary" type="submit" disabled={recoverPending}>{recoverPending ? 'Buscando…' : 'Descargar constancia'}</button>
                <button className="btn btn-link" type="button" onClick={() => { setRecoverOpen(false); setRecoverMessage(''); }}>Volver</button>
              </form>
            ) : (
              <button className="btn btn-link" type="button" onClick={() => setRecoverOpen(true)}>
                ¿Ya tiene una solicitud? Recupere su constancia con el código
              </button>
            )}
          </>
        )}
      </section>
    </div>
  );
}
