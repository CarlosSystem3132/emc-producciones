import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { apiPatch, apiPost, ApiError, fetchAllPages, setAccessToken } from '../lib/api';
import type { Company, ExecutiveOut, Lead, Package, Reservation, Rubro, Stand, TokenResponse, UserOut, Zone } from '../lib/types';
import StandMap from './StandMap';

type PanelTab = 'inicio' | 'empresas' | 'stands' | 'paquetes' | 'oportunidades' | 'reservas' | 'ejecutivos';

export default function PanelApp() {
  const [user, setUser] = useState<UserOut | null>(null);
  const [tab, setTab] = useState<PanelTab>('inicio');
  const [stands, setStands] = useState<Stand[]>([]);
  const [leads, setLeads] = useState<Lead[]>([]);
  const [packages, setPackages] = useState<Package[]>([]);
  const [reservations, setReservations] = useState<Reservation[]>([]);
  const [companies, setCompanies] = useState<Company[]>([]);
  const [rubros, setRubros] = useState<Rubro[]>([]);
  const [executives, setExecutives] = useState<ExecutiveOut[]>([]);
  const [zones, setZones] = useState<Zone[]>([]);
  const [selected, setSelected] = useState<Stand | Lead | Package | Reservation | Company | ExecutiveOut | null>(null);
  const [creatingCompany, setCreatingCompany] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function loadPanel(current: UserOut) {
    const prefix = current.role === 'admin' ? '/v1/admin' : '/v1/exec';
    const [standRows, leadRows, reservationRows, companyRows, publicRubros] = await Promise.all([
      fetchAllPages<Stand>(`${prefix}/stands`, { auth: true }),
      fetchAllPages<Lead>(`${prefix}/leads`, { auth: true }),
      fetchAllPages<Reservation>(`${prefix}/reservations`, { auth: true }),
      fetchAllPages<Company>(`${prefix}/companies`, { auth: true }),
      fetchAllPages<Pick<Rubro, 'id' | 'name'>>('/v1/public/rubros'),
    ]);
    setStands(standRows);
    setLeads(leadRows);
    setReservations(reservationRows);
    setCompanies(companyRows);
    setRubros(publicRubros.map((rubro, index) => ({ ...rubro, active: true, priority: index })));
    if (current.role === 'admin') {
      const [packageRows, zoneRows, executiveRows] = await Promise.all([
        fetchAllPages<Package>('/v1/admin/packages', { auth: true }),
        fetchAllPages<Zone>('/v1/admin/zones', { auth: true }),
        fetchAllPages<ExecutiveOut>('/v1/admin/executives', { auth: true }),
      ]);
      setPackages(packageRows);
      setZones(zoneRows);
      setExecutives(executiveRows);
    } else {
      const publicPackages = await fetchAllPages<Omit<Package, 'active' | 'sort_order'>>('/v1/public/packages');
      setPackages(publicPackages.map((item, index) => ({ ...item, active: true, sort_order: index })));
    }
  }

  useEffect(() => {
    let active = true;
    apiPost<TokenResponse>('/v1/auth/refresh').then(async (session) => {
      if (!active) return;
      setAccessToken(session.access_token);
      setUser(session.user);
      await loadPanel(session.user);
    }).catch(() => undefined);
    return () => { active = false; setAccessToken(null); };
  }, []);

  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError('');
    const data = new FormData(event.currentTarget);
    try {
      const session = await apiPost<TokenResponse>('/v1/auth/login', {
        email: String(data.get('email') ?? ''),
        password: String(data.get('password') ?? ''),
      });
      setAccessToken(session.access_token);
      setUser(session.user);
      await loadPanel(session.user);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo iniciar sesión.');
    } finally {
      setBusy(false);
    }
  }

  async function logout() {
    try { await apiPost('/v1/auth/logout', undefined, { auth: true }); } catch { /* limpiar sesión local */ }
    setAccessToken(null);
    setUser(null);
    setStands([]);
    setLeads([]);
    setPackages([]);
    setZones([]);
    setReservations([]);
    setCompanies([]);
    setRubros([]);
    setExecutives([]);
  }

  async function saveStand(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (user?.role !== 'admin' || !selected || !('zone_id' in selected)) return;
    const form = new FormData(event.currentTarget);
    const enabled = form.get('enabled') === 'on';
    if (!enabled && selected.enabled && !window.confirm(`¿Inhabilitar el stand ${selected.code}?`)) return;
    setBusy(true);
    setError('');
    try {
      const updated = await apiPatch<Stand>(`/v1/admin/stands/${selected.id}`, {
        code: String(form.get('code') ?? ''),
        zone_id: Number(form.get('zone_id')),
        type: String(form.get('type') ?? ''),
        area_m2: Number(form.get('area_m2')),
        price_per_m2: Number(form.get('price_per_m2')),
        currency: String(form.get('currency') ?? ''),
        map_ref: String(form.get('map_ref') ?? ''),
        location_label: String(form.get('location_label') ?? ''),
        notes: String(form.get('notes') ?? ''),
        enabled,
      }, { auth: true });
      setStands((rows) => rows.map((row) => row.id === updated.id ? updated : row));
      setSelected(updated);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo guardar el stand.');
    } finally {
      setBusy(false);
    }
  }

  async function savePackage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (user?.role !== 'admin' || !selected || !('benefits' in selected)) return;
    const form = new FormData(event.currentTarget);
    const active = form.get('active') === 'on';
    if (!active && selected.active && !window.confirm(`¿Desactivar el paquete ${selected.name}?`)) return;
    setBusy(true);
    setError('');
    try {
      const updated = await apiPatch<Package>(`/v1/admin/packages/${selected.id}`, {
        name: String(form.get('name') ?? ''),
        description: String(form.get('description') ?? ''),
        price: Number(form.get('price')),
        currency: String(form.get('currency') ?? ''),
        benefits: String(form.get('benefits') ?? '').split('\n').map((item) => item.trim()).filter(Boolean),
        applies_to: String(form.get('applies_to') ?? 'ambos'),
        active,
        sort_order: Number(form.get('sort_order')),
      }, { auth: true });
      setPackages((rows) => rows.map((row) => row.id === updated.id ? updated : row));
      setSelected(updated);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo guardar el paquete.');
    } finally {
      setBusy(false);
    }
  }

  async function saveCompany(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!user || !selected || !('legal_name' in selected)) return;
    const company = selected as Company;
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError('');
    try {
      const updated = await apiPatch<Company>(`${user.role === 'admin' ? '/v1/admin' : '/v1/exec'}/companies/${company.id}`, {
        legal_name: String(form.get('legal_name')).trim(),
        country: String(form.get('country')).trim(),
        department: String(form.get('department') ?? '').trim() || null,
        city: String(form.get('city') ?? '').trim() || null,
        rubro_id: Number(form.get('rubro_id')) || null,
        tax_id: String(form.get('tax_id') ?? '').trim() || null,
        website: String(form.get('website') ?? '').trim() || null,
      }, { auth: true });
      setCompanies((rows) => rows.map((row) => row.id === updated.id ? updated : row));
      setSelected(updated);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo guardar la empresa.');
    } finally {
      setBusy(false);
    }
  }

  async function createCompany(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!user) return;
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError('');
    try {
      const created = await apiPost<Company>(`${user.role === 'admin' ? '/v1/admin' : '/v1/exec'}/companies`, {
        legal_name: String(form.get('legal_name')).trim(),
        country: String(form.get('country')).trim(),
        department: String(form.get('department') ?? '').trim() || null,
        city: String(form.get('city') ?? '').trim() || null,
        rubro_id: Number(form.get('rubro_id')) || null,
        contact: {
          full_name: String(form.get('contact_name') ?? '').trim() || null,
          position: String(form.get('contact_position') ?? '').trim() || null,
          email: String(form.get('contact_email') ?? '').trim() || null,
          whatsapp_e164: String(form.get('contact_whatsapp') ?? '').trim() || null,
          is_primary: true,
        },
      }, { auth: true });
      setCompanies((rows) => [created, ...rows]);
      setCreatingCompany(false);
      setSelected(created);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo crear la empresa.');
    } finally {
      setBusy(false);
    }
  }

  async function saveExecutive(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (user?.role !== 'admin' || !selected || !('profile' in selected)) return;
    const executive = selected as ExecutiveOut;
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError('');
    try {
      const updated = await apiPatch<ExecutiveOut>(`/v1/admin/executives/${executive.id}/profile`, {
        display_name: String(form.get('display_name')).trim(),
        job_title: String(form.get('job_title') ?? '').trim() || null,
        whatsapp_e164: String(form.get('whatsapp_e164') ?? '').trim() || null,
        public_email: String(form.get('public_email') ?? '').trim() || null,
        accepts_assignments: form.get('accepts_assignments') === 'on',
      }, { auth: true });
      setExecutives((rows) => rows.map((row) => row.id === updated.id ? updated : row));
      setSelected(updated);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo guardar el perfil del ejecutivo.');
    } finally {
      setBusy(false);
    }
  }

  async function changeStandStatus(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (user?.role !== 'admin' || !selected || !('zone_id' in selected)) return;
    const form = new FormData(event.currentTarget);
    const targetStatus = String(form.get('to_status'));
    if (targetStatus !== selected.status && !window.confirm(`¿Cambiar el stand ${selected.code} a ${targetStatus.replaceAll('_', ' ')}?`)) return;
    setBusy(true);
    setError('');
    try {
      const updated = await apiPost<Stand>(`/v1/admin/stands/${selected.id}/transition`, {
        to_status: targetStatus,
        reason: String(form.get('reason') ?? '').trim() || null,
      }, { auth: true });
      setStands((rows) => rows.map((row) => row.id === updated.id ? updated : row));
      setSelected(updated);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo cambiar el estado del stand.');
    } finally {
      setBusy(false);
    }
  }

  async function saveActivity(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!user || !selected || !('code' in selected) || !('stage' in selected)) return;
    const lead = selected as Lead;
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    setBusy(true);
    setError('');
    try {
      await apiPost(`${user.role === 'admin' ? '/v1/admin' : '/v1/exec'}/leads/${lead.id}/activities`, {
        type: String(form.get('type')),
        summary: String(form.get('summary')).trim(),
        next_action_at: String(form.get('next_action_at') ?? '') || null,
      }, { auth: true });
      await loadPanel(user);
      setSelected({ ...lead, last_activity_at: new Date().toISOString() });
      formElement.reset();
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo registrar la actividad.');
    } finally {
      setBusy(false);
    }
  }

  async function changeLeadStage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!user || !selected || !('stage' in selected) || !('code' in selected)) return;
    const lead = selected as Lead;
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError('');
    try {
      const updated = await apiPost<Lead>(`${user.role === 'admin' ? '/v1/admin' : '/v1/exec'}/leads/${lead.id}/stage`, {
        stage: String(form.get('stage')),
        reason: String(form.get('reason') ?? '').trim() || null,
      }, { auth: true });
      setLeads((rows) => rows.map((row) => row.id === updated.id ? updated : row));
      setSelected(updated);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo actualizar la etapa.');
    } finally {
      setBusy(false);
    }
  }

  async function reserveStand(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!user || !selected || !('stage' in selected) || !('code' in selected)) return;
    const lead = selected as Lead;
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError('');
    try {
      const standId = Number(form.get('stand_id'));
      const packageId = String(form.get('package_id') ?? '');
      const created = await apiPost<Reservation>(`/v1/exec/stands/${standId}/reserve`, {
        lead_id: lead.id,
        package_id: packageId ? Number(packageId) : null,
      }, { auth: true });
      setReservations((rows) => [created, ...rows]);
      await loadPanel(user);
      setSelected(created);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo reservar el stand.');
    } finally {
      setBusy(false);
    }
  }

  async function updateReservation(event: FormEvent<HTMLFormElement>, action: 'sell' | 'release') {
    event.preventDefault();
    if (!user || !selected || !('stand_id' in selected) || !('status' in selected)) return;
    const reservation = selected as Reservation;
    const form = new FormData(event.currentTarget);
    if (!window.confirm(action === 'sell' ? '¿Confirmar la venta de este stand?' : '¿Liberar esta reserva?')) return;
    setBusy(true);
    setError('');
    try {
      const prefix = user.role === 'admin' ? '/v1/admin' : '/v1/exec';
      if (action === 'sell') {
        await apiPost(`${prefix}/reservations/${reservation.id}/sell`, {
          total_amount: Number(form.get('total_amount')),
          advance_amount: String(form.get('advance_amount') ?? '') ? Number(form.get('advance_amount')) : null,
          notes: String(form.get('notes') ?? '').trim() || null,
        }, { auth: true });
      } else {
        await apiPost(`${prefix}/reservations/${reservation.id}/release`, {
          reason: String(form.get('reason') ?? '').trim(),
          stage: 'descartado',
        }, { auth: true });
      }
      setSelected(null);
      await loadPanel(user);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo actualizar la reserva.');
    } finally {
      setBusy(false);
    }
  }

  if (!user) return (
    <main className="panel-login-wrap">
      <form className="panel-login" onSubmit={login}>
        <p className="section-tag">EMC Producciones</p>
        <h1>Acceso comercial</h1>
        <label>Correo<input type="email" name="email" autoComplete="username" required /></label>
        <label>Contraseña<input type="password" name="password" autoComplete="current-password" required /></label>
        {error && <p role="alert">{error}</p>}
        <button className="btn btn-primary" disabled={busy}>{busy ? 'Ingresando…' : 'Ingresar'}</button>
      </form>
    </main>
  );

  const available = stands.filter((stand) => stand.public_status === 'disponible').length;
  const held = stands.filter((stand) => stand.status === 'bloqueado_temporal').length;
  const sold = stands.filter((stand) => stand.status === 'vendido').length;

  return (
    <main className="panel-shell">
      <header className="panel-topbar">
        <a href="/" aria-label="EMC Producciones">EMC <span>· Panel comercial</span></a>
        <div>{user.full_name} <button type="button" onClick={logout}>Salir</button></div>
      </header>
      <div className="panel-content">
        <nav className="panel-nav" aria-label="Navegación del panel">
          {(['inicio', 'empresas', 'stands', ...(user.role === 'admin' ? ['paquetes' as const, 'ejecutivos' as const] : []), 'oportunidades', 'reservas'] as PanelTab[]).map((item) => (
            <button key={item} className={tab === item ? 'active' : ''} onClick={() => setTab(item)}>
              {item === 'inicio' ? 'Inicio' : item === 'empresas' ? 'Empresas' : item === 'stands' ? 'Plano e inventario' : item === 'paquetes' ? 'Paquetes' : item === 'ejecutivos' ? 'Ejecutivos' : item === 'oportunidades' ? 'Oportunidades' : 'Reservas y ventas'}
            </button>
          ))}
        </nav>
        {tab === 'empresas' && <section>
          <h1>Empresas</h1>
          {error && <p role="alert">{error}</p>}
          <button className="btn btn-primary" onClick={() => { setError(''); setCreatingCompany(true); }}>Agregar empresa</button>
          <div className="panel-list">{companies.map((company) => (
            <button key={company.id} onClick={() => { setError(''); setSelected(company); }}>
              <strong>{company.legal_name}</strong><span>{company.country}{company.city ? ` · ${company.city}` : ''}</span>
              <small>{company.seguimiento?.replaceAll('_', ' ') ?? 'Sin seguimiento'}{company.do_not_contact ? ' · No contactar' : ''}</small>
            </button>
          ))}{companies.length === 0 && <p>No hay empresas en tu cartera.</p>}</div>
        </section>}
        {tab === 'ejecutivos' && user.role === 'admin' && <section>
          <h1>Ejecutivos</h1>
          <p>Completa el WhatsApp real de cada ejecutivo para habilitar la asignación automática.</p>
          <div className="panel-list">{executives.map((executive) => (
            <button key={executive.id} onClick={() => { setError(''); setSelected(executive); }}>
              <strong>{executive.profile?.display_name ?? executive.full_name}</strong><span>{executive.email}</span>
              <small>{executive.profile?.whatsapp_e164 ?? 'Falta WhatsApp'} · {executive.load ?? 0} oportunidades</small>
            </button>
          ))}{executives.length === 0 && <p>No hay ejecutivos creados.</p>}</div>
        </section>}
        {tab === 'inicio' && <section>
          <h1>Hola, {user.full_name}</h1>
          <div className="panel-kpis">
            <article><span>Disponibles</span><strong>{available}</strong></article>
            <article><span>Bloqueados</span><strong>{held}</strong></article>
            <article><span>Vendidos</span><strong>{sold}</strong></article>
            <article><span>Oportunidades</span><strong>{leads.length}</strong></article>
          </div>
          <p>Inventario actualizado desde el sistema comercial.</p>
        </section>}
        {tab === 'stands' && <section>
          <h1>Plano e inventario</h1>
          {error && <p role="alert">{error}</p>}
          <StandMap stands={stands} onSelect={setSelected} />
          <div className="panel-stand-grid">{stands.map((stand) => (
            <button key={stand.id} className={`panel-stand ${stand.enabled ? stand.status : 'inhabilitado'}`} onClick={() => setSelected(stand)}>
              <strong>{stand.code}</strong><span>{stand.enabled ? stand.status.replaceAll('_', ' ') : 'Inhabilitado'}</span>
            </button>
          ))}</div>
        </section>}
        {tab === 'paquetes' && user.role === 'admin' && <section>
          <h1>Paquetes comerciales</h1>
          {error && <p role="alert">{error}</p>}
          <div className="panel-list">{packages.map((item) => (
            <button key={item.id} onClick={() => { setError(''); setSelected(item); }}>
              <strong>{item.name}</strong><span>{item.currency} {Number(item.price).toLocaleString('es-BO')}</span>
              <small>{item.active ? 'Activo' : 'Inactivo'} · {item.applies_to}</small>
            </button>
          ))}{packages.length === 0 && <p>No hay paquetes cargados.</p>}</div>
        </section>}
        {tab === 'oportunidades' && <section>
          <h1>Oportunidades</h1>
          <div className="panel-list">{leads.map((lead) => (
            <button key={lead.id} onClick={() => setSelected(lead)}>
              <strong>{lead.code}</strong><span>{lead.stage.replaceAll('_', ' ')}</span><small>{lead.message ?? 'Solicitud comercial'}</small>
            </button>
          ))}{leads.length === 0 && <p>No hay oportunidades asignadas.</p>}</div>
        </section>}
        {tab === 'reservas' && <section>
          <h1>Reservas y ventas</h1>
          {error && <p role="alert">{error}</p>}
          <div className="panel-list">{reservations.map((reservation) => {
            const stand = stands.find((row) => row.id === reservation.stand_id);
            const lead = leads.find((row) => row.id === reservation.lead_id);
            return <button key={reservation.id} onClick={() => { setError(''); setSelected(reservation); }}>
              <strong>{stand?.code ?? `Stand #${reservation.stand_id}`} · {lead?.code ?? `EMC-${reservation.lead_id}`}</strong>
              <span>{reservation.status === 'vendido' ? 'Vendido' : 'Reservado'}</span>
              <small>{reservation.currency ?? '$us'} {reservation.total_amount ?? 'Pendiente de venta'}</small>
            </button>;
          })}{reservations.length === 0 && <p>No hay reservas asignadas.</p>}</div>
        </section>}
      </div>
      {selected && <div className="panel-modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setSelected(null); }}>
        <section className="panel-modal" role="dialog" aria-modal="true">
          <button className="panel-modal-close" onClick={() => setSelected(null)} aria-label="Cerrar">×</button>
          {'zone_id' in selected ? <>
            <span className="section-tag">Inventario</span><h2>Stand {selected.code}</h2>
            <dl><dt>Estado</dt><dd>{selected.enabled ? selected.status.replaceAll('_', ' ') : 'Inhabilitado'}</dd><dt>Área</dt><dd>{selected.area_m2} m²</dd><dt>Precio por m²</dt><dd>{selected.currency} {selected.price_per_m2}</dd><dt>Zona</dt><dd>{selected.zone_id}</dd><dt>Ubicación</dt><dd>{selected.location_label ?? '—'}</dd></dl>
            {error && <p role="alert">{error}</p>}
            {user.role === 'admin' && <form className="panel-edit-form" onSubmit={saveStand}>
              <label>Código<input name="code" defaultValue={selected.code} required maxLength={20} /></label>
              <label>Zona<select name="zone_id" defaultValue={selected.zone_id}>{zones.map((zone) => <option key={zone.id} value={zone.id}>{zone.name}</option>)}</select></label>
              <label>Tipo<select name="type" defaultValue={selected.type}><option value="interior">Interior</option><option value="exterior">Exterior</option></select></label>
              <label>Área (m²)<input name="area_m2" type="number" min="0.01" step="0.01" defaultValue={selected.area_m2} required /></label>
              <label>Precio por m²<input name="price_per_m2" type="number" min="0" step="0.01" defaultValue={selected.price_per_m2} required /></label>
              <label>Moneda<input name="currency" defaultValue={selected.currency} required maxLength={8} /></label>
              <label>Referencia del plano<input name="map_ref" defaultValue={selected.map_ref ?? ''} maxLength={60} /></label>
              <label>Ubicación visible<input name="location_label" defaultValue={selected.location_label ?? ''} maxLength={120} /></label>
              <label>Notas<textarea name="notes" defaultValue={selected.notes ?? ''} /></label>
              <label className="panel-check"><input type="checkbox" name="enabled" defaultChecked={selected.enabled} /> Habilitado</label>
              <button className="btn btn-primary" disabled={busy}>Guardar stand</button>
            </form>}
            {user.role === 'admin' && <form className="panel-edit-form" onSubmit={changeStandStatus}>
              <h3>Cambiar estado</h3>
              <label>Nuevo estado<select name="to_status" defaultValue={selected.status}><option value="disponible">Disponible</option><option value="reservado">Reservado</option><option value="vendido">Vendido</option></select></label>
              <label>Motivo<input name="reason" required maxLength={60} /></label>
              <button className="btn btn-secondary" disabled={busy}>Aplicar transición</button>
            </form>}
          </> : 'benefits' in selected ? <>
            <span className="section-tag">Paquete comercial</span><h2>{selected.name}</h2>
            {error && <p role="alert">{error}</p>}
            <form className="panel-edit-form" onSubmit={savePackage}>
              <label>Nombre<input name="name" defaultValue={selected.name} required maxLength={80} /></label>
              <label>Descripción<textarea name="description" defaultValue={selected.description ?? ''} /></label>
              <label>Precio por stand<input name="price" type="number" min="0" step="0.01" defaultValue={selected.price} required /></label>
              <label>Moneda<input name="currency" defaultValue={selected.currency} required maxLength={8} /></label>
              <label>Beneficios (uno por línea)<textarea name="benefits" defaultValue={selected.benefits.join('\n')} rows={6} /></label>
              <label>Aplica a<select name="applies_to" defaultValue={selected.applies_to}><option value="ambos">Interior y exterior</option><option value="interior">Interior</option><option value="exterior">Exterior</option></select></label>
              <label>Orden<input name="sort_order" type="number" min="0" step="1" defaultValue={selected.sort_order} /></label>
              <label className="panel-check"><input type="checkbox" name="active" defaultChecked={selected.active} /> Activo</label>
              <button className="btn btn-primary" disabled={busy}>Guardar paquete</button>
            </form>
          </> : 'stage' in selected ? <>
            <span className="section-tag">Oportunidad</span><h2>{(selected as Lead).code}</h2>
            <dl><dt>Etapa</dt><dd>{(selected as Lead).stage}</dd><dt>Empresa</dt><dd>{(selected as Lead).company_id}</dd><dt>Última actividad</dt><dd>{(selected as Lead).last_activity_at ? new Date((selected as Lead).last_activity_at!).toLocaleString('es-BO') : '—'}</dd></dl>
            {error && <p role="alert">{error}</p>}
            <form className="panel-edit-form" onSubmit={changeLeadStage}>
              <h3>Seguimiento</h3>
              <label>Etapa<select name="stage" defaultValue={(selected as Lead).stage}><option value="nuevo">Nuevo</option><option value="contactado">Contactado</option><option value="interesado">Interesado</option><option value="propuesta_enviada">Propuesta enviada</option><option value="negociacion">Negociación</option><option value="reservado">Reservado</option><option value="vendido">Vendido</option><option value="descartado">Descartado</option></select></label>
              <label>Motivo (obligatorio al descartar)<input name="reason" maxLength={200} /></label>
              <button className="btn btn-primary" disabled={busy}>Actualizar etapa</button>
            </form>
            <form className="panel-edit-form" onSubmit={saveActivity}>
              <h3>Registrar actividad</h3>
              <label>Tipo<select name="type"><option value="llamada">Llamada</option><option value="whatsapp">WhatsApp</option><option value="correo">Correo</option><option value="reunion">Reunión</option><option value="nota">Nota</option></select></label>
              <label>Resumen<textarea name="summary" required minLength={1} /></label>
              <label>Próxima acción<input name="next_action_at" type="datetime-local" /></label>
              <button className="btn btn-secondary" disabled={busy}>Guardar actividad</button>
            </form>
            <form className="panel-edit-form" onSubmit={reserveStand}>
              <h3>Reservar stand disponible</h3>
              <label>Stand<select name="stand_id" required defaultValue="">{stands.filter((stand) => stand.enabled && stand.status === 'disponible').map((stand) => <option key={stand.id} value={stand.id}>{stand.code} · {stand.location_label ?? stand.type}</option>)}</select></label>
              <label>Paquete<select name="package_id"><option value="">Beneficios básicos</option>{packages.filter((item) => item.active).map((item) => <option key={item.id} value={item.id}>{item.name} · {item.currency} {item.price}</option>)}</select></label>
              <button className="btn btn-primary" disabled={busy || stands.every((stand) => !stand.enabled || stand.status !== 'disponible')}>Reservar para esta oportunidad</button>
            </form>
          </> : 'profile' in selected ? <>
            <span className="section-tag">Ejecutivo</span><h2>{(selected as ExecutiveOut).full_name}</h2>
            <p>{(selected as ExecutiveOut).email} · {(selected as ExecutiveOut).load ?? 0} oportunidades abiertas</p>
            {error && <p role="alert">{error}</p>}
            <form className="panel-edit-form" onSubmit={saveExecutive}>
              <label>Nombre visible<input name="display_name" defaultValue={(selected as ExecutiveOut).profile?.display_name ?? (selected as ExecutiveOut).full_name} required maxLength={120} /></label>
              <label>Cargo<input name="job_title" defaultValue={(selected as ExecutiveOut).profile?.job_title ?? ''} maxLength={120} /></label>
              <label>WhatsApp (E.164)<input name="whatsapp_e164" type="tel" pattern="^\+[1-9][0-9]{7,14}$" placeholder="+591..." defaultValue={(selected as ExecutiveOut).profile?.whatsapp_e164 ?? ''} /></label>
              <label>Correo público<input name="public_email" type="email" defaultValue={(selected as ExecutiveOut).profile?.public_email ?? ''} /></label>
              <label className="panel-check"><input type="checkbox" name="accepts_assignments" defaultChecked={(selected as ExecutiveOut).profile?.accepts_assignments ?? true} /> Recibir asignaciones</label>
              <button className="btn btn-primary" disabled={busy}>Guardar perfil</button>
            </form>
          </> : 'legal_name' in selected ? <>
            <span className="section-tag">Empresa</span><h2>{(selected as Company).legal_name}</h2>
            <dl><dt>Seguimiento</dt><dd>{(selected as Company).seguimiento?.replaceAll('_', ' ') ?? 'Sin seguimiento'}</dd><dt>Origen</dt><dd>{(selected as Company).origin ?? '—'}</dd><dt>Ejecutivo</dt><dd>{(selected as Company).owner_executive_id ?? 'Sin asignar'}</dd></dl>
            {error && <p role="alert">{error}</p>}
            <form className="panel-edit-form" onSubmit={saveCompany}>
              <label>Razón social<input name="legal_name" defaultValue={(selected as Company).legal_name} required maxLength={200} /></label>
              <label>País<input name="country" defaultValue={(selected as Company).country} required maxLength={60} /></label>
              <label>Departamento<input name="department" defaultValue={(selected as Company).department ?? ''} maxLength={80} /></label>
              <label>Ciudad<input name="city" defaultValue={(selected as Company).city ?? ''} maxLength={80} /></label>
              <label>Rubro<select name="rubro_id" defaultValue={(selected as Company).rubro_id ?? ''}><option value="">Sin rubro</option>{rubros.filter((item) => item.active).map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
              <label>NIT<input name="tax_id" defaultValue={(selected as Company).tax_id ?? ''} maxLength={40} /></label>
              <label>Sitio web<input name="website" type="url" defaultValue={(selected as Company).website ?? ''} maxLength={200} /></label>
              <button className="btn btn-primary" disabled={busy}>Guardar empresa</button>
            </form>
          </> : <>
            <span className="section-tag">Reserva</span>
            <h2>Stand {stands.find((stand) => stand.id === (selected as Reservation).stand_id)?.code ?? (selected as Reservation).stand_id}</h2>
            <dl><dt>Estado</dt><dd>{(selected as Reservation).status}</dd><dt>Oportunidad</dt><dd>{leads.find((lead) => lead.id === (selected as Reservation).lead_id)?.code ?? (selected as Reservation).lead_id}</dd><dt>Monto</dt><dd>{(selected as Reservation).currency ?? '$us'} {(selected as Reservation).total_amount ?? 'Por confirmar'}</dd></dl>
            {error && <p role="alert">{error}</p>}
            {(selected as Reservation).status === 'reservado' && <>
              <form className="panel-edit-form" onSubmit={(event) => updateReservation(event, 'sell')}>
                <h3>Registrar venta</h3>
                <label>Monto total<input name="total_amount" type="number" min="0.01" step="0.01" defaultValue={(selected as Reservation).total_amount ?? ''} required /></label>
                <label>Anticipo<input name="advance_amount" type="number" min="0" step="0.01" /></label>
                <label>Notas<textarea name="notes" /></label>
                <button className="btn btn-primary" disabled={busy}>Confirmar venta</button>
              </form>
              <form className="panel-edit-form" onSubmit={(event) => updateReservation(event, 'release')}>
                <h3>Liberar reserva</h3>
                <label>Motivo<input name="reason" required maxLength={200} /></label>
                <button className="btn btn-secondary" disabled={busy}>Liberar stand</button>
              </form>
            </>}
          </>}
        </section>
      </div>}
      {creatingCompany && <div className="panel-modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setCreatingCompany(false); }}>
        <section className="panel-modal" role="dialog" aria-modal="true">
          <button className="panel-modal-close" onClick={() => setCreatingCompany(false)} aria-label="Cerrar">×</button>
          <span className="section-tag">Nueva empresa</span><h2>Agregar a la cartera</h2>
          {error && <p role="alert">{error}</p>}
          <form className="panel-edit-form" onSubmit={createCompany}>
            <label>Razón social<input name="legal_name" required minLength={1} maxLength={200} /></label>
            <label>País<input name="country" required maxLength={60} defaultValue="Bolivia" /></label>
            <label>Departamento<input name="department" maxLength={80} /></label>
            <label>Ciudad<input name="city" maxLength={80} /></label>
            <label>Rubro<select name="rubro_id" defaultValue=""><option value="">Sin rubro</option>{rubros.filter((item) => item.active).map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
            <h3>Contacto principal (opcional)</h3>
            <label>Nombre<input name="contact_name" maxLength={120} /></label>
            <label>Cargo<input name="contact_position" maxLength={120} /></label>
            <label>Correo<input name="contact_email" type="email" /></label>
            <label>WhatsApp (E.164)<input name="contact_whatsapp" type="tel" maxLength={20} /></label>
            <button className="btn btn-primary" disabled={busy}>Crear empresa</button>
          </form>
        </section>
      </div>}
    </main>
  );
}
