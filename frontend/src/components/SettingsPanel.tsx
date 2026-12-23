import { askConfirm } from '../lib/dialog';
import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import BackupButton from './BackupButton';
import { apiGet, apiPatch, apiPost, apiPut, ApiError } from '../lib/api';
import type { Rubro, UserOut } from '../lib/types';

/** Configuración del administrador (`docs/03` §3.12). Cada sección guarda sus claves. */

type Section =
  | 'empresa'
  | 'reservas'
  | 'precios'
  | 'horario'
  | 'evento'
  | 'documentos'
  | 'legales'
  | 'rubros'
  | 'usuarios'
  | 'respaldos';

const SECTIONS: { id: Section; label: string }[] = [
  { id: 'empresa', label: 'Empresa' },
  { id: 'reservas', label: 'Reservas' },
  { id: 'precios', label: 'Precios' },
  { id: 'horario', label: 'Horario' },
  { id: 'evento', label: 'Evento' },
  { id: 'documentos', label: 'Documentos' },
  { id: 'legales', label: 'Textos legales' },
  { id: 'rubros', label: 'Rubros' },
  { id: 'usuarios', label: 'Usuarios' },
  { id: 'respaldos', label: 'Respaldos' },
];

interface LegalField {
  campo: string;
  valor: string;
}

interface TimeWindow {
  days: string;
  from: string;
  to: string;
}

const EMPTY_WINDOW: TimeWindow = { days: 'lun-sab', from: '08:00', to: '18:00' };

async function putSetting(key: string, value: unknown): Promise<void> {
  await apiPut(`/v1/admin/settings/${key}`, { value }, { auth: true });
}

async function getSetting<T>(key: string, fallback: T): Promise<T> {
  try {
    const row = await apiGet<{ key: string; value: T }>(`/v1/admin/settings/${key}`, { auth: true });
    return row.value ?? fallback;
  } catch {
    return fallback;
  }
}

export default function SettingsPanel() {
  const [section, setSection] = useState<Section>('empresa');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  // Empresa
  const [org, setOrg] = useState<Record<string, string>>({});
  const [legalFields, setLegalFields] = useState<LegalField[]>([]);
  // Reservas
  const [holdMinutes, setHoldMinutes] = useState('30');
  const [holdWarnMinutes, setHoldWarnMinutes] = useState('10');
  const [maxStands, setMaxStands] = useState('3');
  const [negotiationMinutes, setNegotiationMinutes] = useState('');
  const [negotiationWarnMinutes, setNegotiationWarnMinutes] = useState('10');
  const [newLeadHours, setNewLeadHours] = useState('4');
  const [inactiveDays, setInactiveDays] = useState('7');
  // Precios
  const [currency, setCurrency] = useState('$us');
  const [basePerM2, setBasePerM2] = useState('');
  const [benefits, setBenefits] = useState('');
  const [paymentTerms, setPaymentTerms] = useState('');
  const [proposalValidity, setProposalValidity] = useState('');
  const [execMaxDiscount, setExecMaxDiscount] = useState('0');
  // Horario
  const [timezone, setTimezone] = useState('America/La_Paz');
  const [businessHours, setBusinessHours] = useState<TimeWindow>(EMPTY_WINDOW);
  const [automationWindow, setAutomationWindow] = useState<TimeWindow>(EMPTY_WINDOW);
  // Evento
  const [event, setEvent] = useState({ name: '', event_date: '', venue: '', goals_occupancy: '' });
  // Documentos
  const [documentPage, setDocumentPage] = useState('letter');
  // Textos legales
  const [legalTexts, setLegalTexts] = useState({
    leyenda_constancia: '',
    frase_baja_invitaciones: '',
    aviso_datos: '',
  });
  // Rubros
  const [rubros, setRubros] = useState<Rubro[]>([]);
  const [newRubro, setNewRubro] = useState('');
  // Usuarios
  const [admins, setAdmins] = useState<UserOut[]>([]);
  const [creatingAdmin, setCreatingAdmin] = useState(false);

  useEffect(() => {
    let cancelled = false;
    async function load() {
      setBusy(true);
      try {
        const [
          orgValue,
          legalFieldValue,
          holdValue,
          holdWarnValue,
          maxStandsValue,
          negotiationValue,
          negotiationWarnValue,
          newLeadValue,
          inactiveValue,
          currencyValue,
          baseValue,
          benefitsValue,
          paymentValue,
          validityValue,
          discountValue,
          timezoneValue,
          businessValue,
          automationValue,
          pageValue,
          legalTextsValue,
          rubroRows,
          userRows,
          eventRow,
        ] = await Promise.all([
          getSetting<Record<string, string>>('org.profile', {}),
          getSetting<Record<string, LegalField>>('org.legal_fields', {}),
          getSetting<number>('hold.minutes', 30),
          getSetting<number>('hold.warning_minutes', 10),
          getSetting<number>('hold.max_stands', 3),
          getSetting<number | null>('negotiation.minutes', null),
          getSetting<number>('negotiation.warning_minutes', 10),
          getSetting<number>('alerts.new_lead_hours', 4),
          getSetting<number>('alerts.inactive_days', 7),
          getSetting<string>('pricing.currency', '$us'),
          getSetting<number | null>('pricing.base_per_m2', null),
          getSetting<string[]>('stand.basic_benefits', []),
          getSetting<string>('pricing.payment_terms', ''),
          getSetting<string>('pricing.proposal_validity', ''),
          getSetting<number>('discount.exec_max_pct', 0),
          getSetting<string>('business.timezone', 'America/La_Paz'),
          getSetting<TimeWindow>('business.hours', EMPTY_WINDOW),
          getSetting<TimeWindow>('automation.window', EMPTY_WINDOW),
          getSetting<string>('document.page', 'letter'),
          getSetting<Record<string, string>>('legal.texts', {}),
          apiGet<{ items: Rubro[] }>('/v1/admin/rubros', { auth: true }),
          apiGet<{ items: UserOut[] }>('/v1/admin/users', { auth: true }),
          apiGet<{ name: string; event_date: string | null; venue: string | null; goals: Record<string, unknown> | null }>(
            '/v1/admin/event',
            { auth: true },
          ),
        ]);
        if (cancelled) return;
        setOrg(orgValue ?? {});
        setLegalFields(Object.values(legalFieldValue ?? {}).filter((item) => item && typeof item === 'object'));
        setHoldMinutes(String(holdValue ?? 30));
        setHoldWarnMinutes(String(holdWarnValue ?? 10));
        setMaxStands(String(maxStandsValue ?? 3));
        setNegotiationMinutes(negotiationValue === null || negotiationValue === undefined ? '' : String(negotiationValue));
        setNegotiationWarnMinutes(String(negotiationWarnValue ?? 10));
        setNewLeadHours(String(newLeadValue ?? 4));
        setInactiveDays(String(inactiveValue ?? 7));
        setCurrency(currencyValue ?? '$us');
        setBasePerM2(baseValue === null || baseValue === undefined ? '' : String(baseValue));
        setBenefits((benefitsValue ?? []).join('\n'));
        setPaymentTerms(paymentValue ?? '');
        setProposalValidity(validityValue ?? '');
        setExecMaxDiscount(String(discountValue ?? 0));
        setTimezone(timezoneValue ?? 'America/La_Paz');
        setBusinessHours({ ...EMPTY_WINDOW, ...(businessValue ?? {}) });
        setAutomationWindow({ ...EMPTY_WINDOW, ...(automationValue ?? {}) });
        setDocumentPage(pageValue ?? 'letter');
        setLegalTexts({
          leyenda_constancia: legalTextsValue?.leyenda_constancia ?? '',
          frase_baja_invitaciones: legalTextsValue?.frase_baja_invitaciones ?? '',
          aviso_datos: legalTextsValue?.aviso_datos ?? '',
        });
        setRubros(rubroRows.items ?? []);
        setAdmins((userRows.items ?? []).filter((row) => row.role === 'admin'));
        setEvent({
          name: eventRow?.name ?? '',
          event_date: eventRow?.event_date ?? '',
          venue: eventRow?.venue ?? '',
          goals_occupancy: String((eventRow?.goals as Record<string, unknown> | null)?.ocupacion ?? ''),
        });
      } catch (reason) {
        if (!cancelled) {
          setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo cargar la configuración.');
        }
      } finally {
        if (!cancelled) setBusy(false);
      }
    }
    void load();
    return () => {
      cancelled = true;
    };
  }, []);

  async function save(sectionToSave: Section, submitEvent: FormEvent<HTMLFormElement>) {
    submitEvent.preventDefault();
    setBusy(true);
    setError('');
    setNotice('');
    try {
      if (sectionToSave === 'empresa') {
        await putSetting('org.profile', org);
        await putSetting(
          'org.legal_fields',
          Object.fromEntries(legalFields.filter((f) => f.campo).map((f, index) => [String(index), f])),
        );
      } else if (sectionToSave === 'reservas') {
        await putSetting('hold.minutes', Number(holdMinutes));
        await putSetting('hold.warning_minutes', Number(holdWarnMinutes));
        await putSetting('hold.max_stands', Number(maxStands));
        // DEC-01: la duración de la negociación se configura antes de producción.
        await putSetting('negotiation.minutes', negotiationMinutes === '' ? null : Number(negotiationMinutes));
        await putSetting('negotiation.warning_minutes', Number(negotiationWarnMinutes));
        await putSetting('alerts.new_lead_hours', Number(newLeadHours));
        await putSetting('alerts.inactive_days', Number(inactiveDays));
      } else if (sectionToSave === 'precios') {
        await putSetting('pricing.currency', currency);
        await putSetting('pricing.base_per_m2', basePerM2 === '' ? null : Number(basePerM2));
        await putSetting(
          'stand.basic_benefits',
          benefits.split('\n').map((line) => line.trim()).filter(Boolean),
        );
        await putSetting('pricing.payment_terms', paymentTerms);
        await putSetting('pricing.proposal_validity', proposalValidity);
        await putSetting('discount.exec_max_pct', Number(execMaxDiscount));
      } else if (sectionToSave === 'horario') {
        await putSetting('business.timezone', timezone);
        await putSetting('business.hours', businessHours);
        await putSetting('automation.window', automationWindow);
      } else if (sectionToSave === 'evento') {
        await apiPut(
          '/v1/admin/event',
          {
            name: event.name,
            event_date: event.event_date || null,
            venue: event.venue || null,
            goals: event.goals_occupancy ? { ocupacion: Number(event.goals_occupancy) } : null,
          },
          { auth: true },
        );
      } else if (sectionToSave === 'documentos') {
        await putSetting('document.page', documentPage);
      } else if (sectionToSave === 'legales') {
        await putSetting('legal.texts', legalTexts);
      }
      setNotice('Configuración guardada.');
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo guardar la configuración.');
    } finally {
      setBusy(false);
    }
  }

  async function saveRubro(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError('');
    setNotice('');
    try {
      if (!newRubro.trim()) return;
      await apiPost('/v1/admin/rubros', { name: newRubro.trim() }, { auth: true });
      const rows = await apiGet<{ items: Rubro[] }>('/v1/admin/rubros', { auth: true });
      setRubros(rows.items ?? []);
      setNewRubro('');
      setNotice('Rubro creado.');
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo crear el rubro.');
    } finally {
      setBusy(false);
    }
  }

  async function updateRubro(rubro: Rubro, patch: { name?: string; priority?: number; active?: boolean }) {
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await apiPatch(`/v1/admin/rubros/${rubro.id}`, patch, { auth: true });
      setRubros((rows) => rows.map((row) => (row.id === rubro.id ? { ...row, ...patch } : row)));
      setNotice('Rubro actualizado.');
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo actualizar el rubro.');
    } finally {
      setBusy(false);
    }
  }

  async function createAdmin(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const form = new FormData(event.currentTarget);
      await apiPost(
        '/v1/admin/users',
        {
          email: String(form.get('email')).trim().toLowerCase(),
          full_name: String(form.get('full_name')).trim(),
          role: 'admin',
          password: String(form.get('password')),
        },
        { auth: true },
      );
      const rows = await apiGet<{ items: UserOut[] }>('/v1/admin/users', { auth: true });
      setAdmins((rows.items ?? []).filter((row) => row.role === 'admin'));
      setCreatingAdmin(false);
      setNotice('Administrador creado.');
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo crear el administrador.');
    } finally {
      setBusy(false);
    }
  }

  async function adminAction(target: UserOut, action: 'block' | 'unblock' | 'deactivate') {
    if (!await askConfirm(`¿Confirmar la acción «${action}» sobre ${target.full_name}?`)) return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      await apiPost(`/v1/admin/users/${target.id}/${action}`, undefined, { auth: true });
      const rows = await apiGet<{ items: UserOut[] }>('/v1/admin/users', { auth: true });
      setAdmins((rows.items ?? []).filter((row) => row.role === 'admin'));
      setNotice('Usuario actualizado.');
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo actualizar el usuario.');
    } finally {
      setBusy(false);
    }
  }

  return (
    <section>
      <h1>Configuración</h1>
      {error && <p role="alert">{error}</p>}
      {notice && <p role="status">{notice}</p>}
      <div className="panel-toolbar">
        {SECTIONS.map((item) => (
          <button
            key={item.id}
            type="button"
            className={section === item.id ? 'btn btn-primary' : 'btn btn-secondary'}
            onClick={() => setSection(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>
      {busy && <p role="status">Guardando…</p>}

      {section === 'empresa' && (
        <form className="panel-form" onSubmit={(event) => save('empresa', event)}>
          <label>Razón social*<input required value={org.legal_name ?? ''} onChange={(e) => setOrg({ ...org, legal_name: e.target.value })} /></label>
          <label>NIT*<input required value={org.nit ?? ''} onChange={(e) => setOrg({ ...org, nit: e.target.value })} /></label>
          <label>Correo de envío*<input type="email" required value={org.email ?? ''} onChange={(e) => setOrg({ ...org, email: e.target.value })} /></label>
          <label>Contacto*<input required value={org.contact ?? ''} onChange={(e) => setOrg({ ...org, contact: e.target.value })} /></label>
          <label>Dirección*<input required value={org.address ?? ''} onChange={(e) => setOrg({ ...org, address: e.target.value })} /></label>
          <label>Teléfono<input value={org.phone ?? ''} onChange={(e) => setOrg({ ...org, phone: e.target.value })} /></label>
          <label>WhatsApp<input value={org.whatsapp ?? ''} onChange={(e) => setOrg({ ...org, whatsapp: e.target.value })} /></label>
          <label>Ciudad<input value={org.city ?? ''} onChange={(e) => setOrg({ ...org, city: e.target.value })} /></label>
          <label>Sitio web<input value={org.website ?? ''} onChange={(e) => setOrg({ ...org, website: e.target.value })} /></label>
          <label>Logo (URL)<input value={org.logo ?? ''} onChange={(e) => setOrg({ ...org, logo: e.target.value })} /></label>
          <fieldset>
            <legend>Datos legales adicionales</legend>
            {legalFields.map((field, index) => (
              <div key={index} className="panel-form-row">
                <input placeholder="Campo" value={field.campo} onChange={(e) => setLegalFields(legalFields.map((f, i) => (i === index ? { ...f, campo: e.target.value } : f)))} />
                <input placeholder="Valor" value={field.valor} onChange={(e) => setLegalFields(legalFields.map((f, i) => (i === index ? { ...f, valor: e.target.value } : f)))} />
                <button type="button" className="btn is-danger" onClick={() => setLegalFields(legalFields.filter((_, i) => i !== index))}>Quitar</button>
              </div>
            ))}
            <button type="button" className="btn btn-secondary" onClick={() => setLegalFields([...legalFields, { campo: '', valor: '' }])}>Agregar campo</button>
          </fieldset>
          <button className="btn btn-primary" disabled={busy}>Guardar</button>
        </form>
      )}

      {section === 'reservas' && (
        <form className="panel-form" onSubmit={(event) => save('reservas', event)}>
          <label>Duración del bloqueo (min)<input type="number" min={1} value={holdMinutes} onChange={(e) => setHoldMinutes(e.target.value)} /></label>
          <label>Aviso de bloqueo (min antes de vencer)<input type="number" min={1} value={holdWarnMinutes} onChange={(e) => setHoldWarnMinutes(e.target.value)} /></label>
          <label>Máximo de stands por solicitud<input type="number" min={1} value={maxStands} onChange={(e) => setMaxStands(e.target.value)} /></label>
          <label>Duración de la negociación (min; obligatoria antes de producción)<input type="number" min={1} value={negotiationMinutes} placeholder="Sin configurar" onChange={(e) => setNegotiationMinutes(e.target.value)} /></label>
          <label>Aviso de negociación (min antes de vencer)<input type="number" min={1} value={negotiationWarnMinutes} onChange={(e) => setNegotiationWarnMinutes(e.target.value)} /></label>
          <label>Horas laborales para el primer contacto<input type="number" min={1} value={newLeadHours} onChange={(e) => setNewLeadHours(e.target.value)} /></label>
          <label>Días de alerta por inactividad<input type="number" min={1} value={inactiveDays} onChange={(e) => setInactiveDays(e.target.value)} /></label>
          <button className="btn btn-primary" disabled={busy}>Guardar</button>
        </form>
      )}

      {section === 'precios' && (
        <form className="panel-form" onSubmit={(event) => save('precios', event)}>
          <label>Moneda<input value={currency} onChange={(e) => setCurrency(e.target.value)} /></label>
          <label>Precio base por m²<input type="number" step="0.01" min={0} value={basePerM2} onChange={(e) => setBasePerM2(e.target.value)} /></label>
          <label>Beneficios básicos del stand (uno por línea)<textarea rows={6} value={benefits} onChange={(e) => setBenefits(e.target.value)} /></label>
          <label>Forma de pago<input value={paymentTerms} onChange={(e) => setPaymentTerms(e.target.value)} /></label>
          <label>Vigencia de propuestas<input value={proposalValidity} onChange={(e) => setProposalValidity(e.target.value)} /></label>
          <label>Descuento máximo del ejecutivo (%)<input type="number" min={0} max={100} value={execMaxDiscount} onChange={(e) => setExecMaxDiscount(e.target.value)} /></label>
          <button className="btn btn-primary" disabled={busy}>Guardar</button>
        </form>
      )}

      {section === 'horario' && (
        <form className="panel-form" onSubmit={(event) => save('horario', event)}>
          <label>Zona horaria<input value={timezone} onChange={(e) => setTimezone(e.target.value)} /></label>
          <fieldset>
            <legend>Días y horas laborales</legend>
            <label>Días<input value={businessHours.days} onChange={(e) => setBusinessHours({ ...businessHours, days: e.target.value })} placeholder="lun-vie" /></label>
            <label>Desde<input type="time" value={businessHours.from} onChange={(e) => setBusinessHours({ ...businessHours, from: e.target.value })} /></label>
            <label>Hasta<input type="time" value={businessHours.to} onChange={(e) => setBusinessHours({ ...businessHours, to: e.target.value })} /></label>
          </fieldset>
          <fieldset>
            <legend>Ventana operativa de la automatización</legend>
            <label>Días<input value={automationWindow.days} onChange={(e) => setAutomationWindow({ ...automationWindow, days: e.target.value })} placeholder="lun-sab" /></label>
            <label>Desde<input type="time" value={automationWindow.from} onChange={(e) => setAutomationWindow({ ...automationWindow, from: e.target.value })} /></label>
            <label>Hasta<input type="time" value={automationWindow.to} onChange={(e) => setAutomationWindow({ ...automationWindow, to: e.target.value })} /></label>
          </fieldset>
          <button className="btn btn-primary" disabled={busy}>Guardar</button>
        </form>
      )}

      {section === 'evento' && (
        <form className="panel-form" onSubmit={(event) => save('evento', event)}>
          <label>Nombre<input required value={event.name} onChange={(e) => setEvent({ ...event, name: e.target.value })} /></label>
          <label>Fecha<input value={event.event_date} onChange={(e) => setEvent({ ...event, event_date: e.target.value })} /></label>
          <label>Lugar<textarea rows={2} value={event.venue} onChange={(e) => setEvent({ ...event, venue: e.target.value })} /></label>
          <label>Meta de ocupación (stands)<input type="number" min={0} value={event.goals_occupancy} onChange={(e) => setEvent({ ...event, goals_occupancy: e.target.value })} /></label>
          <button className="btn btn-primary" disabled={busy}>Guardar</button>
        </form>
      )}

      {section === 'documentos' && (
        <form className="panel-form" onSubmit={(event) => save('documentos', event)}>
          <label>Tamaño de hoja de los PDF
            <select value={documentPage} onChange={(e) => setDocumentPage(e.target.value)}>
              <option value="letter">Carta</option>
              <option value="A4">A4</option>
            </select>
          </label>
          <button className="btn btn-primary" disabled={busy}>Guardar</button>
        </form>
      )}

      {section === 'legales' && (
        <form className="panel-form" onSubmit={(event) => save('legales', event)}>
          <label>Leyenda de la constancia<textarea rows={3} value={legalTexts.leyenda_constancia} onChange={(e) => setLegalTexts({ ...legalTexts, leyenda_constancia: e.target.value })} /></label>
          <label>Frase de baja de las invitaciones<textarea rows={2} value={legalTexts.frase_baja_invitaciones} onChange={(e) => setLegalTexts({ ...legalTexts, frase_baja_invitaciones: e.target.value })} /></label>
          <label>Aviso de datos<textarea rows={2} value={legalTexts.aviso_datos} onChange={(e) => setLegalTexts({ ...legalTexts, aviso_datos: e.target.value })} /></label>
          <button className="btn btn-primary" disabled={busy}>Guardar</button>
        </form>
      )}

      {section === 'rubros' && (
        <div>
          <form className="panel-form" onSubmit={saveRubro}>
            <label>Nuevo rubro<input value={newRubro} onChange={(e) => setNewRubro(e.target.value)} /></label>
            <button className="btn btn-primary" disabled={busy || !newRubro.trim()}>Crear</button>
          </form>
          <ul className="panel-list">
            {rubros.map((rubro) => (
              <li key={rubro.id} className="panel-list-row">
                <input
                  className="panel-row-grow"
                  aria-label="Nombre del rubro"
                  defaultValue={rubro.name}
                  onBlur={(e) => e.target.value !== rubro.name && void updateRubro(rubro, { name: e.target.value })}
                />
                <label className="panel-row-order">Orden<input type="number" defaultValue={rubro.priority} onBlur={(e) => void updateRubro(rubro, { priority: Number(e.target.value) })} /></label>
                <button type="button" className="btn btn-secondary" onClick={() => void updateRubro(rubro, { active: !rubro.active })}>
                  {rubro.active ? 'Desactivar' : 'Activar'}
                </button>
              </li>
            ))}
          </ul>
        </div>
      )}

      {section === 'usuarios' && (
        <div>
          <div className="panel-toolbar">
            <button type="button" className="btn btn-primary" disabled={busy} onClick={() => setCreatingAdmin((value) => !value)}>
              {creatingAdmin ? 'Cancelar' : 'Crear administrador'}
            </button>
          </div>
          {creatingAdmin && (
            <form className="panel-form" onSubmit={createAdmin}>
              <label>Nombre completo*<input name="full_name" required maxLength={120} /></label>
              <label>Correo de acceso*<input name="email" type="email" required /></label>
              <label>Contraseña*<input name="password" type="password" minLength={8} maxLength={128} required /></label>
              <button className="btn btn-primary" disabled={busy}>Crear administrador</button>
            </form>
          )}
          <ul className="panel-list">
            {admins.map((admin) => (
              <li key={admin.id} className="panel-list-row">
                <div className="panel-row-main">
                  <strong>{admin.full_name}</strong>
                  <span>{admin.email}</span>
                  <small>Estado: {admin.status}</small>
                </div>
                <div className="panel-row-actions">
                  {admin.status === 'activo' ? (
                    <button type="button" className="btn is-danger" disabled={busy} onClick={() => void adminAction(admin, 'block')}>Bloquear</button>
                  ) : (
                    <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => void adminAction(admin, 'unblock')}>Desbloquear</button>
                  )}
                  <button type="button" className="btn is-danger" disabled={busy || admin.status === 'inactivo'} onClick={() => void adminAction(admin, 'deactivate')}>Desactivar</button>
                </div>
              </li>
            ))}
          </ul>
          <p>La gestión completa de ejecutivos está en «Ejecutivos».</p>
        </div>
      )}

      {section === 'respaldos' && (
        <div>
          <p>
            El respaldo se realiza de manera manual desde el panel (`docs/09` §17): la descarga
            incluye empresas, contactos, oportunidades, reservas y ventas en un libro de Excel.
          </p>
          <BackupButton mode="admin" />
          <p>
            Los ejecutivos descargan el respaldo de su cartera desde «Mis reportes». No hay
            respaldos automáticos configurados.
          </p>
        </div>
      )}
    </section>
  );
}
