import { useEffect, useState } from 'react';
import type { FormEvent } from 'react';
import { apiGet, apiPatch, apiPost, apiPut, ApiError, fetchAllPages, restoreSession, setAccessToken } from '../lib/api';
import type { Company, DashboardData, ExecutiveHome, ExecutiveOut, InviteResult, Lead, Package, Reservation, Rubro, Stand, StandEvent, TokenResponse, UserOut, Zone } from '../lib/types';
import DocumentsPanel from './DocumentsPanel';
import DuplicatesPanel from './DuplicatesPanel';
import ChatFaqPanel from './ChatFaqPanel';
import ImportCompaniesPanel from './ImportCompaniesPanel';
import NotificationsBell, { notificationLabel } from './NotificationsBell';
import OutboundPanel from './OutboundPanel';
import SettingsPanel from './SettingsPanel';
import AuditPanel from './AuditPanel';
import StandMap from './StandMap';
import TemplatesPanel from './TemplatesPanel';

type PanelTab = 'inicio' | 'empresas' | 'importar' | 'duplicados' | 'stands' | 'paquetes' | 'oportunidades' | 'reservas' | 'ejecutivos' | 'plantillas' | 'documentos' | 'envios' | 'chat' | 'configuracion' | 'auditoria' | 'perfil';

/** Menú de paneles (`docs/03` §3 y §4). */
const TAB_LABELS: Record<PanelTab, string> = {
  inicio: 'Inicio',
  empresas: 'Empresas',
  importar: 'Importar',
  duplicados: 'Duplicados',
  stands: 'Plano e inventario',
  paquetes: 'Paquetes',
  oportunidades: 'Oportunidades',
  reservas: 'Reservas y ventas',
  ejecutivos: 'Ejecutivos',
  plantillas: 'Plantillas',
  documentos: 'Documentos',
  envios: 'Envíos',
  chat: 'Chat y FAQ',
  configuracion: 'Configuración',
  auditoria: 'Auditoría',
  perfil: 'Mi perfil',
};

export default function PanelApp() {
  const [user, setUser] = useState<UserOut | null>(null);
  const [tab, setTab] = useState<PanelTab>('inicio');
  const [menuOpen, setMenuOpen] = useState(false);
  const [stands, setStands] = useState<Stand[]>([]);
  const [leads, setLeads] = useState<Lead[]>([]);
  const [packages, setPackages] = useState<Package[]>([]);
  const [reservations, setReservations] = useState<Reservation[]>([]);
  const [companies, setCompanies] = useState<Company[]>([]);
  const [rubros, setRubros] = useState<Rubro[]>([]);
  const [executives, setExecutives] = useState<ExecutiveOut[]>([]);
  const [selfProfile, setSelfProfile] = useState<ExecutiveOut | null>(null);
  const [zones, setZones] = useState<Zone[]>([]);
  const [selected, setSelected] = useState<Stand | Lead | Package | Reservation | Company | ExecutiveOut | null>(null);
  const [creatingCompany, setCreatingCompany] = useState(false);
  const [creatingExecutive, setCreatingExecutive] = useState(false);
  const [creatingDirectSale, setCreatingDirectSale] = useState(false);
  /** `docs/03` §3.3–3.4: crear stand, ajuste masivo de precio y crear paquete. */
  const [creatingStand, setCreatingStand] = useState(false);
  const [creatingPackage, setCreatingPackage] = useState(false);
  const [bulkPricing, setBulkPricing] = useState(false);
  /** Historial del stand (`docs/03` §3.3: pestaña «Historial» de la ventana). */
  const [standEvents, setStandEvents] = useState<StandEvent[]>([]);
  /** Venta directa (`docs/03` §3.5.1): líneas elegidas y monto editable con motivo. */
  const [directSaleItems, setDirectSaleItems] = useState<Record<number, number | null>>({});
  const [directSaleTotal, setDirectSaleTotal] = useState('');
  const [directSaleReason, setDirectSaleReason] = useState('');
  const [wizardCompany, setWizardCompany] = useState<number | null>(null);
  const [selectedCompanies, setSelectedCompanies] = useState<number[]>([]);
  const [stageFilter, setStageFilter] = useState('');
  const [reassignTarget, setReassignTarget] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');
  const [booting, setBooting] = useState(true);
  const [bootstrapError, setBootstrapError] = useState('');
  const [issuedExecutivePassword, setIssuedExecutivePassword] = useState('');
  const [resetToken, setResetToken] = useState<string | null>(() =>
    typeof window === 'undefined' ? null : new URLSearchParams(window.location.search).get('reset_token'),
  );
  const [recovering, setRecovering] = useState(false);
  const [summary, setSummary] = useState<DashboardData | null>(null);
  const [homeSummary, setHomeSummary] = useState<ExecutiveHome | null>(null);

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
      const [publicPackages, profile] = await Promise.all([
        fetchAllPages<Omit<Package, 'active' | 'sort_order'>>('/v1/public/packages'),
        apiGet<ExecutiveOut>('/v1/exec/profile', { auth: true }),
      ]);
      setPackages(publicPackages.map((item, index) => ({ ...item, active: true, sort_order: index })));
      setSelfProfile(profile);
    }
    // Inicio (`docs/03` §3.1 y §4.1): metas y alertas calculadas por la API.
    try {
      if (current.role === 'admin') {
        setSummary(await apiGet<DashboardData>('/v1/admin/dashboard', { auth: true }));
      } else {
        setHomeSummary(await apiGet<ExecutiveHome>('/v1/exec/home', { auth: true }));
      }
    } catch {
      // El panel sigue funcionando con los datos ya cargados.
    }
  }

  async function restorePanelSession(isActive: () => boolean = () => true) {
    setBooting(true);
    setBootstrapError('');
    try {
      const session = await restoreSession();
      if (!isActive()) return;
      if (!session) {
        setUser(null);
        setBooting(false);
        return;
      }
      await loadPanel(session.user);
      if (!isActive()) return;
      setUser(session.user);
      setBooting(false);
    } catch {
      if (!isActive()) return;
      setBootstrapError('No se pudo recuperar la sesión. Comprueba la conexión e inténtalo de nuevo.');
      setBooting(false);
    }
  }

  useEffect(() => {
    let active = true;
    void restorePanelSession(() => active);
    return () => { active = false; };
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
      await loadPanel(session.user);
      setUser(session.user);
      setBootstrapError('');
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
    setSelfProfile(null);
    setStands([]);
    setLeads([]);
    setPackages([]);
    setZones([]);
    setReservations([]);
    setCompanies([]);
    setRubros([]);
    setExecutives([]);
  }

  async function inviteCompanies(companyIds: number[]) {
    if (companyIds.length === 0) return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const result = await apiPost<InviteResult>(
        `${user?.role === 'admin' ? '/v1/admin' : '/v1/exec'}/companies/invite`,
        { company_ids: companyIds },
        { auth: true },
      );
      const motivos = result.omitidas.length
        ? ` · omitidas: ${result.omitidas.map((item) => `#${item.company_id} (${item.motivo.replaceAll('_', ' ')})`).join(', ')}`
        : '';
      setNotice(`Invitaciones en cola: ${result.invitadas}${motivos}`);
      setSelectedCompanies([]);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudieron encolar las invitaciones.');
    } finally {
      setBusy(false);
    }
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
      const updatedUser = await apiPatch<UserOut>(`/v1/admin/users/${executive.id}`, {
        full_name: String(form.get('full_name')).trim(),
        email: String(form.get('email')).trim().toLowerCase(),
      }, { auth: true });
      const updated = await apiPatch<ExecutiveOut>(`/v1/admin/executives/${executive.id}/profile`, {
        display_name: String(form.get('display_name')).trim(),
        job_title: String(form.get('job_title') ?? '').trim() || null,
        experience: String(form.get('experience') ?? '').trim() || null,
        whatsapp_e164: String(form.get('whatsapp_e164') ?? '').trim() || null,
        public_email: String(form.get('public_email') ?? '').trim() || null,
        accepts_assignments: form.get('accepts_assignments') === 'on',
        sales_goal: String(form.get('sales_goal') ?? '') ? Number(form.get('sales_goal')) : null,
      }, { auth: true });
      const result = { ...updated, ...updatedUser };
      setExecutives((rows) => rows.map((row) => row.id === result.id ? result : row));
      setSelected(result);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo guardar el perfil del ejecutivo.');
    } finally {
      setBusy(false);
    }
  }

  async function createExecutive(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (user?.role !== 'admin') return;
    const form = new FormData(event.currentTarget);
    const formElement = event.currentTarget;
    setBusy(true); setError(''); setNotice('');
    try {
      const created = await apiPost<UserOut>('/v1/admin/users', {
        full_name: String(form.get('full_name')).trim(),
        email: String(form.get('email')).trim().toLowerCase(),
        role: 'ejecutivo',
        password: String(form.get('password')),
        display_name: String(form.get('display_name')).trim() || null,
        job_title: String(form.get('job_title')).trim() || null,
        whatsapp_e164: String(form.get('whatsapp_e164')).trim() || null,
        public_email: String(form.get('public_email')).trim() || null,
        accepts_assignments: form.get('accepts_assignments') === 'on',
      }, { auth: true });
      setCreatingExecutive(false);
      setNotice(`Cuenta creada para ${created.email}. El ejecutivo ingresa con el correo y contraseña definidos.`);
      formElement.reset();
      await loadPanel(user);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo crear el ejecutivo.');
    } finally { setBusy(false); }
  }

  async function changeExecutiveStatus(action: 'block' | 'unblock' | 'deactivate') {
    if (user?.role !== 'admin' || !selected || !('profile' in selected)) return;
    const executive = selected as ExecutiveOut;
    const labels = { block: 'bloquear', unblock: 'desbloquear', deactivate: 'desactivar' };
    if (!window.confirm(`¿Confirmas ${labels[action]} la cuenta de ${executive.full_name}?`)) return;
    setBusy(true); setError('');
    try {
      const updated = await apiPost<UserOut>(`/v1/admin/users/${executive.id}/${action}`, undefined, { auth: true });
      const result = { ...executive, ...updated };
      setExecutives((rows) => rows.map((row) => row.id === result.id ? result : row));
      setSelected(result);
      setNotice(`Cuenta ${action === 'block' ? 'bloqueada' : action === 'unblock' ? 'desbloqueada' : 'desactivada'}.`);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo cambiar el estado de la cuenta.');
    } finally { setBusy(false); }
  }

  async function resetExecutivePassword() {
    if (user?.role !== 'admin' || !selected || !('profile' in selected)) return;
    const executive = selected as ExecutiveOut;
    if (!window.confirm(`Se generará una contraseña nueva para ${executive.full_name}. ¿Continuar?`)) return;
    setBusy(true); setError(''); setIssuedExecutivePassword('');
    try {
      const response = await apiPost<UserOut & { new_password: string }>(`/v1/admin/users/${executive.id}/reset-password`, undefined, { auth: true });
      setIssuedExecutivePassword(response.new_password);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo restablecer la contraseña.');
    } finally { setBusy(false); }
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

  async function updateReservation(event: FormEvent<HTMLFormElement>, action: 'sell' | 'release' | 'cancel') {
    event.preventDefault();
    if (!user || !selected || !('stand_id' in selected) || !('status' in selected)) return;
    const reservation = selected as Reservation;
    const form = new FormData(event.currentTarget);
    const confirmText = action === 'sell'
      ? '¿Confirmar la venta de este stand?'
      : action === 'cancel'
        ? '¿Cancelar esta venta/reserva? El stand volverá a estar disponible.'
        : '¿Liberar esta reserva?';
    if (!window.confirm(confirmText)) return;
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
        // `docs/05` §3.5–3.6: el motivo es obligatorio y la etapa destino la elige el usuario.
        const payload = {
          reason: String(form.get('reason') ?? '').trim(),
          stage: String(form.get('stage') ?? '') || 'descartado',
        };
        await apiPost(
          action === 'cancel'
            ? `/v1/admin/reservations/${reservation.id}/cancel`
            : `${prefix}/reservations/${reservation.id}/release`,
          payload,
          { auth: true },
        );
      }
      setSelected(null);
      await loadPanel(user);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo actualizar la reserva.');
    } finally {
      setBusy(false);
    }
  }

  async function createDirectSale(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (user?.role !== 'admin') return;
    const form = new FormData(event.currentTarget);
    const items = stands.filter((stand) => form.get(`stand_${stand.id}`) === 'on').map((stand) => ({
      stand_id: stand.id,
      package_id: Number(form.get(`package_${stand.id}`)) || null,
    }));
    if (items.length === 0) { setError('Selecciona al menos un stand.'); return; }
    // `docs/03` §3.5.1: la empresa puede ser existente o nueva (avisa de duplicados).
    const companyId = Number(form.get('company_id') ?? '') || null;
    const newLegalName = String(form.get('new_legal_name') ?? '').trim();
    if (!companyId && !newLegalName) { setError('Elige una empresa existente o escribe la razón social de una nueva.'); return; }
    const override = directSaleTotal !== '' && Number(directSaleTotal) !== directSaleTotalCalc;
    if (override && !directSaleReason.trim()) {
      setError('Indica el motivo del cambio de monto.');
      return;
    }
    // `docs/03` §3.5.1: «Registrar venta» confirma antes de aplicar.
    const total = override ? Number(directSaleTotal) : directSaleTotalCalc;
    if (!window.confirm(`¿Registrar la venta directa por ${total.toFixed(2)}?`)) return;
    setBusy(true); setError('');
    try {
      await apiPost('/v1/admin/reservations/direct-sale', {
        company_id: companyId,
        company: companyId ? undefined : {
          legal_name: newLegalName,
          country: String(form.get('new_country') ?? '').trim() || 'Bolivia',
          tax_id: String(form.get('new_tax_id') ?? '').trim() || null,
          rubro_id: Number(form.get('new_rubro_id') ?? '') || null,
        },
        executive_id: Number(form.get('executive_id')),
        total_amount: total,
        advance_amount: form.get('advance_amount') ? Number(form.get('advance_amount')) : null,
        items,
        notes: [
          String(form.get('notes') ?? '').trim(),
          override ? `Monto ajustado (calculado ${directSaleTotalCalc.toFixed(2)}): ${directSaleReason.trim()}` : '',
        ].filter(Boolean).join(' · ') || null,
      }, { auth: true });
      setCreatingDirectSale(false);
      setDirectSaleItems({});
      setDirectSaleTotal('');
      setDirectSaleReason('');
      setNotice('Venta directa registrada.');
      await loadPanel(user);
    } catch (reason) { setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo registrar la venta directa.'); }
    finally { setBusy(false); }
  }

  async function bulkReassignCompanies() {
    if (!selectedCompanies.length || !reassignTarget) return;
    setBusy(true); setError('');
    try {
      await apiPost('/v1/admin/companies/bulk-reassign', { company_ids: selectedCompanies, executive_id: Number(reassignTarget) }, { auth: true });
      setSelectedCompanies([]); setNotice('Cartera reasignada.'); await loadPanel(user!);
    } catch (reason) { setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo reasignar la cartera.'); }
    finally { setBusy(false); }
  }

  /** `docs/03` §3.3: crear un stand en el inventario. */
  async function createStand(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (user?.role !== 'admin') return;
    const form = new FormData(event.currentTarget);
    setBusy(true); setError('');
    try {
      const created = await apiPost<Stand>('/v1/admin/stands', {
        code: String(form.get('code') ?? '').trim(),
        zone_id: Number(form.get('zone_id')),
        type: String(form.get('type') ?? ''),
        area_m2: Number(form.get('area_m2')),
        price_per_m2: Number(form.get('price_per_m2')),
        currency: String(form.get('currency') ?? '$us'),
        map_ref: String(form.get('map_ref') ?? '').trim(),
        location_label: String(form.get('location_label') ?? '').trim(),
        notes: String(form.get('notes') ?? '').trim() || null,
      }, { auth: true });
      setStands((rows) => [...rows, created].sort((a, b) => a.id - b.id));
      setCreatingStand(false);
      setSelected(created);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo crear el stand.');
    } finally { setBusy(false); }
  }

  /** `docs/03` §3.3: «Ajustar precio masivo» sobre una selección, con vista previa. */
  async function applyBulkPrice(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (user?.role !== 'admin') return;
    const form = new FormData(event.currentTarget);
    const price = Number(form.get('price_per_m2'));
    const zoneId = String(form.get('zone_id') ?? '') ? Number(form.get('zone_id')) : null;
    const type = String(form.get('type') ?? '') || null;
    const affected = stands.filter(
      (stand) => (!zoneId || stand.zone_id === zoneId) && (!type || stand.type === type),
    );
    const where = [zoneId ? `zona ${zones.find((zone) => zone.id === zoneId)?.name ?? zoneId}` : '', type ? `tipo ${type}` : ''].filter(Boolean).join(', ') || 'todo el inventario';
    if (!window.confirm(`Vista previa: se cambiará el precio por m² a ${price} en ${affected.length} stands (${where}). ¿Continuar?`)) return;
    setBusy(true); setError('');
    try {
      await apiPost('/v1/admin/stands/bulk-price', { price_per_m2: price, zone_id: zoneId, type }, { auth: true });
      setBulkPricing(false);
      setNotice(`Precio por m² actualizado en ${affected.length} stands.`);
      await loadPanel(user);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo ajustar el precio.');
    } finally { setBusy(false); }
  }

  /** `docs/03` §3.4: crear un paquete comercial. */
  async function createPackage(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (user?.role !== 'admin') return;
    const form = new FormData(event.currentTarget);
    setBusy(true); setError('');
    try {
      const created = await apiPost<Package>('/v1/admin/packages', {
        name: String(form.get('name') ?? '').trim(),
        description: String(form.get('description') ?? '').trim() || null,
        price: Number(form.get('price')),
        currency: String(form.get('currency') ?? '$us'),
        benefits: String(form.get('benefits') ?? '').split('\n').map((item) => item.trim()).filter(Boolean),
        applies_to: String(form.get('applies_to') ?? 'ambos'),
        active: form.get('active') === 'on',
        sort_order: Number(form.get('sort_order') ?? 0),
      }, { auth: true });
      setPackages((rows) => [...rows, created]);
      setCreatingPackage(false);
      setSelected(created);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo crear el paquete.');
    } finally { setBusy(false); }
  }

  /** `docs/03` §3.3: historial del stand (`audit_log` + `stand_events`). */
  async function loadStandEvents(standId: number) {
    try {
      setStandEvents(await fetchAllPages<StandEvent>(`/v1/admin/stands/${standId}/events`, { auth: true }));
    } catch {
      setStandEvents([]);
    }
  }

  /** `docs/03` §3.9: «Reasignar cartera» de un ejecutivo hacia otro elegido. */
  async function reassignExecutivePortfolio(executive: ExecutiveOut, targetId: number) {
    const owned = companies.filter((company) => company.owner_executive_id === executive.id);
    if (!owned.length) { setNotice('Este ejecutivo no tiene empresas a su nombre.'); return; }
    if (!window.confirm(`¿Reasignar ${owned.length} empresas de ${executive.full_name} al ejecutivo elegido?`)) return;
    setBusy(true); setError('');
    try {
      await apiPost('/v1/admin/companies/bulk-reassign', {
        company_ids: owned.map((company) => company.id),
        executive_id: targetId,
      }, { auth: true });
      setNotice(`Cartera reasignada: ${owned.length} empresas.`);
      await loadPanel(user!);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo reasignar la cartera.');
    } finally { setBusy(false); }
  }

  async function saveSelfProfile(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (user?.role !== 'ejecutivo') return;
    const form = new FormData(event.currentTarget);
    setBusy(true); setError(''); setNotice('');
    try {
      const updated = await apiPut<ExecutiveOut>('/v1/exec/profile', {
        display_name: String(form.get('display_name') ?? '').trim() || null,
        job_title: String(form.get('job_title') ?? '').trim() || null,
        experience: String(form.get('experience') ?? '').trim() || null,
        public_email: String(form.get('public_email') ?? '').trim() || null,
        avatar_key: String(form.get('avatar_key') ?? '').trim() || null,
      }, { auth: true });
      setSelfProfile(updated); setNotice('Perfil actualizado.');
    } catch (reason) { setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo guardar el perfil.'); }
    finally { setBusy(false); }
  }

  async function changePassword(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    setBusy(true); setError(''); setNotice('');
    try {
      await apiPost('/v1/auth/password/change', {
        current_password: String(form.get('current_password') ?? ''),
        new_password: String(form.get('new_password') ?? ''),
      }, { auth: true });
      setNotice('Contraseña actualizada.'); formElement.reset();
    } catch (reason) { setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo cambiar la contraseña.'); }
    finally { setBusy(false); }
  }

  async function requestRecovery(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true); setError(''); setNotice('');
    try {
      await apiPost('/v1/auth/password/forgot', { email: String(form.get('email') ?? '') });
      setNotice('Si ese correo está registrado, recibirá un enlace para restablecer la contraseña.');
      setRecovering(false);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo enviar la solicitud.');
    } finally { setBusy(false); }
  }

  async function applyResetToken(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const password = String(form.get('new_password') ?? '');
    if (password !== String(form.get('confirm_password') ?? '')) {
      setError('Las contraseñas no coinciden.');
      return;
    }
    setBusy(true); setError(''); setNotice('');
    try {
      await apiPost('/v1/auth/password/reset', { token: resetToken, new_password: password });
      setNotice('Contraseña restablecida. Ya puede ingresar.');
      setResetToken(null);
      window.history.replaceState({}, '', window.location.pathname);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo restablecer la contraseña.');
    } finally { setBusy(false); }
  }

  if (booting) return <main className="panel-login-wrap" role="status"><p>Comprobando acceso al panel…</p></main>;

  if (bootstrapError) return <main className="panel-login-wrap"><section className="panel-login" role="alert">
    <h1>Panel temporalmente no disponible</h1><p>{bootstrapError}</p>
    <button className="btn btn-primary" onClick={() => void restorePanelSession()}>Reintentar sesión</button>
    <button className="btn btn-secondary" onClick={() => { setBootstrapError(''); setAccessToken(null); }}>Ingresar con correo y contraseña</button>
  </section></main>;

  if (!user && resetToken) return (
    <main className="panel-login-wrap">
      <form className="panel-login" onSubmit={applyResetToken}>
        <p className="section-tag">EMC Producciones</p>
        <h1>Nueva contraseña</h1>
        <label>Nueva contraseña<input type="password" name="new_password" autoComplete="new-password" required /></label>
        <label>Repítala<input type="password" name="confirm_password" autoComplete="new-password" required /></label>
        {error && <p role="alert">{error}</p>}
        {notice && <p role="status">{notice}</p>}
        <button className="btn btn-primary" disabled={busy}>{busy ? 'Guardando…' : 'Restablecer contraseña'}</button>
      </form>
    </main>
  );

  if (!user) return (
    <main className="panel-login-wrap">
      <form className="panel-login" onSubmit={login}>
        <p className="section-tag">EMC Producciones</p>
        <h1>Acceso comercial</h1>
        <label>Correo<input type="email" name="email" autoComplete="username" required /></label>
        <label>Contraseña<input type="password" name="password" autoComplete="current-password" required /></label>
        {error && <p role="alert">{error}</p>}
        {notice && <p role="status">{notice}</p>}
        <button className="btn btn-primary" disabled={busy}>{busy ? 'Ingresando…' : 'Ingresar'}</button>
        <button type="button" className="btn btn-link" onClick={() => { setRecovering((value) => !value); setError(''); setNotice(''); }}>
          ¿Olvidó su contraseña?
        </button>
      </form>
      {recovering && (
        <form className="panel-login" onSubmit={requestRecovery}>
          <h2>Recuperar contraseña</h2>
          <label>Correo<input type="email" name="email" autoComplete="username" required /></label>
          {error && <p role="alert">{error}</p>}
          <button className="btn btn-secondary" disabled={busy}>{busy ? 'Enviando…' : 'Enviar enlace'}</button>
        </form>
      )}
    </main>
  );

  const available = stands.filter((stand) => stand.public_status === 'disponible').length;
  const held = stands.filter((stand) => stand.status === 'bloqueado_temporal').length;
  const sold = stands.filter((stand) => stand.status === 'vendido').length;
  const activeLeads = leads.filter((lead) => !['vendido', 'descartado'].includes(lead.stage));
  const newLeads = leads.filter((lead) => lead.stage === 'nuevo' && !lead.first_contact_at);
  const proposalLeads = leads.filter((lead) => lead.stage === 'propuesta_enviada');
  const soldReservations = reservations.filter((reservation) => reservation.status === 'vendido');
  const formatReservationTotals = (field: 'total_amount' | 'advance_amount') => {
    const totals = new Map<string, number>();
    for (const reservation of soldReservations) {
      const currency = reservation.currency ?? 'Moneda no indicada';
      totals.set(currency, (totals.get(currency) ?? 0) + Number(reservation[field] ?? 0));
    }
    return totals.size ? [...totals].map(([currency, amount]) => `${currency} ${amount.toLocaleString('es-BO')}`).join(' · ') : '0';
  };
  const now = Date.now();
  const dueLeads = activeLeads.filter((lead) => lead.next_action_at && new Date(lead.next_action_at).getTime() <= now);
  const expiringStands = stands.filter((stand) => stand.status === 'bloqueado_temporal' && stand.hold_expires_at && new Date(stand.hold_expires_at).getTime() - now <= 10 * 60 * 1000);
  // `docs/03` §3.5.1: el monto total se calcula con `docs/04` §1.8 (el paquete
  // incluye el stand y reemplaza su precio) y solo se edita con motivo.
  const directSaleTotalCalc = Object.entries(directSaleItems).reduce((total, [standId, packageId]) => {
    const stand = stands.find((row) => row.id === Number(standId));
    if (!stand) return total;
    const pack = packageId ? packages.find((item) => item.id === packageId) : null;
    return total + Number(pack?.price ?? Number(stand.area_m2) * Number(stand.price_per_m2));
  }, 0);
  /** Última actividad registrada de la empresa (`docs/03` §3.2). */
  const lastActivityOf = (companyId: number) => {
    const stamps = leads
      .filter((lead) => lead.company_id === companyId && lead.last_activity_at)
      .map((lead) => new Date(lead.last_activity_at as string).getTime());
    return stamps.length ? new Date(Math.max(...stamps)).toLocaleDateString('es-BO') : '—';
  };
  /** Nombre del ejecutivo propietario (`docs/03` §3.2: columna «Ejecutivo»). */
  const executiveNameOf = (company: Company) => {
    const found = executives.find((item) => item.id === company.owner_executive_id);
    if (found) return found.profile?.display_name ?? found.full_name;
    return user && company.owner_executive_id === user.id ? user.full_name : 'Sin ejecutivo';
  };
  const exportCompanies = () => {
    const quote = (value: unknown) => `"${String(value ?? '').replaceAll('"', '""')}"`;
    const csv = [['empresa', 'pais', 'ciudad', 'seguimiento', 'origen', 'no_contactar'], ...companies.map((company) => [company.legal_name, company.country, company.city, company.seguimiento, company.origin, company.do_not_contact ? 'sí' : 'no'])]
      .map((row) => row.map(quote).join(',')).join('\r\n');
    const url = URL.createObjectURL(new Blob([`\uFEFF${csv}`], { type: 'text/csv;charset=utf-8' }));
    const anchor = document.createElement('a'); anchor.href = url; anchor.download = 'empresas-emc.csv'; anchor.click(); URL.revokeObjectURL(url);
  };

  return (
    <main className="panel-shell">
      <header className="panel-topbar">
        <div className="panel-brand-row">
          <button
            type="button"
            className="panel-menu-toggle"
            aria-label={menuOpen ? 'Cerrar menú' : 'Abrir menú'}
            aria-expanded={menuOpen}
            aria-controls="panel-navigation"
            onClick={() => setMenuOpen((open) => !open)}
          ><span /><span /><span /></button>
          <a href="/" aria-label="EMC Producciones">EMC <span>· Panel comercial</span></a>
        </div>
        <div className="panel-user-menu"><NotificationsBell user={user} onOpenTab={(next) => setTab(next as PanelTab)} /><span>{user.full_name}</span><button type="button" onClick={logout}>Salir</button></div>
      </header>
      <div className="panel-content">
        <nav id="panel-navigation" className={`panel-nav${menuOpen ? ' is-open' : ''}`} aria-label="Navegación del panel">
          {(['inicio', 'empresas', 'importar', ...(user.role === 'admin' ? ['duplicados' as const] : []), 'stands', ...(user.role === 'admin' ? ['paquetes' as const, 'ejecutivos' as const, 'plantillas' as const] : []), 'oportunidades', 'reservas', 'documentos', ...(user.role === 'admin' ? ['envios' as const, 'chat' as const, 'configuracion' as const, 'auditoria' as const] : []), 'perfil'] as PanelTab[]).map((item) => (
            <button key={item} className={tab === item ? 'active' : ''} aria-current={tab === item ? 'page' : undefined} onClick={() => { setTab(item); setMenuOpen(false); setError(''); setNotice(''); }}>
              {TAB_LABELS[item]}
            </button>
          ))}
        </nav>
        {tab === 'empresas' && <section>
          <h1>Empresas</h1>
          {error && <p role="alert">{error}</p>}
          {notice && <p role="status">{notice}</p>}
          <div className="panel-toolbar">
            <button className="btn btn-primary" onClick={() => { setError(''); setCreatingCompany(true); }}>Agregar empresa</button>
            <button className="btn btn-secondary" onClick={() => setTab('importar')}>Importar</button>
            {user.role === 'admin' && <button className="btn btn-secondary" onClick={() => setTab('duplicados')}>Revisar duplicados</button>}
            <button className="btn btn-secondary" onClick={exportCompanies}>Exportar CSV</button>
            <button
              className="btn btn-secondary"
              disabled={busy || selectedCompanies.length === 0}
              onClick={() => inviteCompanies(selectedCompanies)}
            >
              Invitar seleccionadas ({selectedCompanies.length})
            </button>
            {user.role === 'admin' && <>
              <label>Reasignar a<select value={reassignTarget} onChange={(event) => setReassignTarget(event.target.value)}><option value="">Elegir ejecutivo</option>{executives.filter((row) => row.status === 'activo').map((row) => <option key={row.id} value={row.id}>{row.profile?.display_name ?? row.full_name}</option>)}</select></label>
              <button className="btn btn-secondary" disabled={busy || !selectedCompanies.length || !reassignTarget} onClick={() => void bulkReassignCompanies()}>Reasignar seleccionadas</button>
            </>}
            <label>Seguimiento<select value={stageFilter} onChange={(event) => setStageFilter(event.target.value)}><option value="">Todas las etapas</option>{['sin_seguimiento', 'invitada', 'nuevo', 'contactado', 'interesado', 'propuesta_enviada', 'negociacion', 'reservado', 'vendido', 'descartado'].map((stage) => <option key={stage} value={stage}>{stage.replaceAll('_', ' ')}</option>)}</select></label>
          </div>
          <div className="panel-list">{companies.filter((company) => !stageFilter || company.seguimiento === stageFilter).map((company) => (
            <div key={company.id} className="panel-list-row">
              <label className="panel-check">
                <input
                  type="checkbox"
                  checked={selectedCompanies.includes(company.id)}
                  onChange={(event) =>
                    setSelectedCompanies((rows) =>
                      event.target.checked ? [...rows, company.id] : rows.filter((id) => id !== company.id),
                    )
                  }
                />
              </label>
              <button onClick={() => { setError(''); setSelected(company); }}>
                <strong>{company.legal_name}</strong>
                <span>
                  {rubros.find((item) => item.id === company.rubro_id)?.name ?? 'Sin rubro'} · {executiveNameOf(company)} ·{' '}
                  {company.country}{company.city ? ` · ${company.city}` : ''}
                </span>
                <small>
                  {company.seguimiento?.replaceAll('_', ' ') ?? 'Sin seguimiento'} · Última actividad: {lastActivityOf(company.id)} ·{' '}
                  {company.contact_status === 'con_contacto' ? 'Contacto ✓' : 'Sin contacto —'}{company.do_not_contact ? ' · No contactar' : ''}
                </small>
              </button>
            </div>
          ))}{companies.length === 0 && <p>No hay empresas en tu cartera.</p>}</div>
        </section>}
        {tab === 'importar' && <ImportCompaniesPanel user={user} executives={executives} onDone={() => loadPanel(user)} />}
        {tab === 'duplicados' && user.role === 'admin' && <DuplicatesPanel companies={companies} onDone={() => loadPanel(user)} />}
        {tab === 'configuracion' && user.role === 'admin' && <SettingsPanel />}
        {tab === 'auditoria' && user.role === 'admin' && <AuditPanel />}
        {tab === 'ejecutivos' && user.role === 'admin' && <section>
          <h1>Ejecutivos</h1>
          <p>Completa el WhatsApp real de cada ejecutivo para habilitar la asignación automática.</p>
          {error && <p role="alert">{error}</p>}{notice && <p role="status">{notice}</p>}
          <div className="panel-toolbar"><button className="btn btn-primary" onClick={() => { setError(''); setCreatingExecutive(true); }}>Crear ejecutivo</button></div>
          <div className="panel-list">{executives.map((executive) => (
            <button key={executive.id} onClick={() => { setError(''); setSelected(executive); }}>
              <strong>{executive.profile?.display_name ?? executive.full_name}</strong><span>{executive.email}</span>
              <small>{executive.profile?.whatsapp_e164 ?? 'Falta WhatsApp'} · {executive.load ?? 0} oportunidades</small>
            </button>
          ))}{executives.length === 0 && <p>No hay ejecutivos creados.</p>}</div>
        </section>}
        {tab === 'documentos' && (
          <DocumentsPanel
            user={user}
            companies={companies}
            wizardCompany={wizardCompany}
            onWizardCompanyHandled={() => setWizardCompany(null)}
          />
        )}
        {tab === 'plantillas' && user.role === 'admin' && <TemplatesPanel />}
        {tab === 'envios' && user.role === 'admin' && <OutboundPanel />}
        {tab === 'chat' && user.role === 'admin' && <ChatFaqPanel />}
        {tab === 'inicio' && <section>
          <h1>Hola, {user.full_name}</h1>
          <div className="panel-kpis">
            {user.role === 'admin' ? <>
              <article><span>Ocupación</span><strong>{stands.length ? `${sold + reservations.filter((item) => item.status === 'reservado').length}/${stands.length}` : '—'}</strong></article>
              <article><span>Disponibles</span><strong>{available}</strong></article>
              <article><span>Reservados</span><strong>{reservations.filter((item) => item.status === 'reservado').length}</strong></article>
              <article><span>Vendidos</span><strong>{sold}</strong></article>
              <article><span>Ventas</span><strong>{formatReservationTotals('total_amount')}</strong></article>
              <article><span>Anticipos</span><strong>{formatReservationTotals('advance_amount')}</strong></article>
              <article><span>Leads sin contactar</span><strong>{newLeads.length}</strong></article>
              <article><span>Avance de meta</span><strong>{summary?.occupancy?.goal ? `${summary.occupancy.occupied}/${summary.occupancy.goal}` : 'Sin meta'}</strong></article>
            </> : <>
              <article><span>Oportunidades activas</span><strong>{activeLeads.length}</strong></article>
              <article><span>Nuevas sin contactar</span><strong>{newLeads.length}</strong></article>
              <article><span>Propuestas enviadas</span><strong>{proposalLeads.length}</strong></article>
              <article><span>Reservas</span><strong>{reservations.filter((item) => item.status === 'reservado').length}</strong></article>
              <article><span>Ventas</span><strong>{soldReservations.length}</strong></article>
              <article><span>Monto vendido</span><strong>{formatReservationTotals('total_amount')}</strong></article>
              <article><span>Avance de meta</span><strong>{homeSummary?.sales_goal ? `${homeSummary.cards.sales}/${homeSummary.sales_goal} ventas` : 'Sin meta'}</strong></article>
            </>}
          </div>
          <p>Inventario actualizado desde el sistema comercial. Bloqueos activos: {held}.</p>
          <h2>Alertas y acciones pendientes</h2>
          <div className="panel-list">
            {newLeads.map((lead) => <button key={`new-${lead.id}`} onClick={() => setSelected(lead)}><strong>Lead sin primer contacto</strong><span>{lead.code}</span></button>)}
            {dueLeads.map((lead) => <button key={`due-${lead.id}`} onClick={() => setSelected(lead)}><strong>Acción de seguimiento vencida</strong><span>{lead.code}</span></button>)}
            {expiringStands.map((stand) => <button key={`hold-${stand.id}`} onClick={() => { setTab('stands'); setSelected(stand); }}><strong>Stand por expirar</strong><span>{stand.code} · {stand.hold_expires_at ? new Date(stand.hold_expires_at).toLocaleTimeString('es-BO') : ''}</span></button>)}
            {newLeads.length === 0 && dueLeads.length === 0 && expiringStands.length === 0 && <p>No hay alertas comerciales activas.</p>}
          </div>
          {(summary || homeSummary) && <><h2>Alertas del sistema</h2><div className="panel-list">
            {((user.role === 'admin' ? summary : homeSummary)?.alerts?.items ?? []).slice(0, 8).map((item) => (
              <button key={item.id} onClick={() => setTab('configuracion')}>
                <strong>{notificationLabel(item.kind)}</strong>
                <span>{item.sent_at ? new Date(item.sent_at).toLocaleString('es-BO') : ''}</span>
              </button>
            ))}
            {((user.role === 'admin' ? summary : homeSummary)?.alerts?.items ?? []).length === 0 && <p>Sin alertas del sistema.</p>}
          </div></>}
          {user.role === 'admin' && <><h2>Embudo</h2><div className="panel-list">{['nuevo', 'contactado', 'interesado', 'propuesta_enviada', 'negociacion', 'reservado', 'vendido', 'descartado'].map((stage) => <article key={stage}><strong>{stage.replaceAll('_', ' ')}</strong><span>{leads.filter((lead) => lead.stage === stage).length}</span></article>)}</div></>}
        </section>}
        {tab === 'perfil' && user.role === 'ejecutivo' && <section>
          <h1>Mi perfil</h1>{error && <p role="alert">{error}</p>}{notice && <p role="status">{notice}</p>}
          <form className="panel-edit-form" onSubmit={saveSelfProfile}>
            <label>Nombre visible<input name="display_name" defaultValue={selfProfile?.profile?.display_name ?? user.full_name} required maxLength={120} /></label>
            <label>Cargo<input name="job_title" defaultValue={selfProfile?.profile?.job_title ?? ''} maxLength={120} /></label>
            <label>Experiencia<textarea name="experience" defaultValue={selfProfile?.profile?.experience ?? ''} /></label>
            <label>Correo público<input name="public_email" type="email" defaultValue={selfProfile?.profile?.public_email ?? ''} /></label>
            <label>Referencia de foto<input name="avatar_key" defaultValue={selfProfile?.profile?.avatar_key ?? ''} maxLength={255} /></label>
            <p>El WhatsApp lo modifica el administrador desde Ejecutivos.</p>
            <button className="btn btn-primary" disabled={busy}>Guardar perfil</button>
          </form>
          <form className="panel-edit-form" onSubmit={changePassword}>
            <h2>Cambiar contraseña</h2>
            <label>Contraseña actual<input name="current_password" type="password" autoComplete="current-password" required /></label>
            <label>Nueva contraseña<input name="new_password" type="password" autoComplete="new-password" minLength={8} maxLength={128} required /></label>
            <button className="btn btn-secondary" disabled={busy}>Actualizar contraseña</button>
          </form>
        </section>}
        {tab === 'stands' && <section>
          <h1>Plano e inventario</h1>
          {error && <p role="alert">{error}</p>}
          {user.role === 'admin' && <div className="panel-toolbar">
            <button className="btn btn-primary" onClick={() => { setError(''); setCreatingStand(true); }}>Crear stand</button>
            <button className="btn btn-secondary" onClick={() => { setError(''); setBulkPricing(true); }}>Ajustar precio masivo</button>
          </div>}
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
          <div className="panel-toolbar"><button className="btn btn-primary" onClick={() => { setError(''); setCreatingPackage(true); }}>Crear paquete</button></div>
          <div className="panel-list">{packages.map((item) => (
            <button key={item.id} onClick={() => { setError(''); setSelected(item); }}>
              <strong>{item.name}</strong><span>{item.currency} {Number(item.price).toLocaleString('es-BO')}</span>
              <small>{item.active ? 'Activo' : 'Inactivo'} · {item.applies_to}{item.description ? ` · ${item.description}` : ''}</small>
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
          {notice && <p role="status">{notice}</p>}
          {user.role === 'admin' && <div className="panel-toolbar"><button className="btn btn-primary" onClick={() => { setError(''); setCreatingDirectSale(true); }}>Registrar venta directa</button><button className="btn btn-secondary" onClick={() => {
            const quote = (value: unknown) => `"${String(value ?? '').replaceAll('"', '""')}"`;
            const csv = [['empresa_id', 'stand_id', 'paquete_id', 'estado', 'monto', 'anticipo', 'ejecutivo_id'], ...reservations.map((row) => [row.lead_id, row.stand_id, row.package_id, row.status, row.total_amount, row.advance_amount, row.executive_id])].map((row) => row.map(quote).join(',')).join('\r\n');
            const url = URL.createObjectURL(new Blob([`\uFEFF${csv}`], { type: 'text/csv;charset=utf-8' })); const anchor = document.createElement('a'); anchor.href = url; anchor.download = 'reservas-ventas.csv'; anchor.click(); URL.revokeObjectURL(url);
          }}>Exportar CSV</button></div>}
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
            <dl>
              <dt>Estado</dt><dd>{selected.enabled ? selected.status.replaceAll('_', ' ') : 'Inhabilitado'}</dd>
              <dt>Zona</dt><dd>{zones.find((zone) => zone.id === selected.zone_id)?.name ?? selected.zone_id}</dd>
              <dt>Ubicación</dt><dd>{selected.location_label ?? '—'}</dd>
              <dt>Tipo</dt><dd>{selected.type}</dd>
              <dt>Área</dt><dd>{selected.area_m2} m²</dd>
              <dt>Precio</dt><dd>{selected.currency} {(Number(selected.area_m2) * Number(selected.price_per_m2)).toLocaleString('es-BO')} ({selected.currency} {selected.price_per_m2} / m²)</dd>
              <dt>Cuenta regresiva</dt><dd>{selected.status === 'bloqueado_temporal' && selected.hold_expires_at
                ? `Bloqueo hasta ${new Date(selected.hold_expires_at).toLocaleString('es-BO')}`
                : '—'}</dd>
              <dt>Empresa</dt><dd>{(() => {
                const reservation = reservations.find((row) => row.stand_id === selected.id && row.status !== 'cancelado');
                const lead = reservation ? leads.find((row) => row.id === reservation.lead_id) : null;
                return lead ? companies.find((company) => company.id === lead.company_id)?.legal_name ?? `Empresa #${lead.company_id}` : '—';
              })()}</dd>
              <dt>Ejecutivo</dt><dd>{(() => {
                const reservation = reservations.find((row) => row.stand_id === selected.id && row.status !== 'cancelado');
                if (!reservation) return '—';
                return executives.find((item) => item.id === reservation.executive_id)?.full_name ?? reservation.executive_id ?? '—';
              })()}</dd>
            </dl>
            <details className="panel-history">
              <summary>Historial</summary>
              <button type="button" className="btn btn-secondary" onClick={() => void loadStandEvents(selected.id)}>Cargar historial</button>
              <ul>{standEvents.map((item) => (
                <li key={item.id}>{new Date(item.created_at).toLocaleString('es-BO')} · {item.from_status ?? '—'} → {item.to_status}{item.reason ? ` · ${item.reason}` : ''}</li>
              ))}</ul>
            </details>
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
            <p>{(selected as ExecutiveOut).email} · {(selected as ExecutiveOut).load ?? 0} oportunidades abiertas · Estado: {(selected as ExecutiveOut).status}</p>
            {error && <p role="alert">{error}</p>}
            {notice && <p role="status">{notice}</p>}
            <form className="panel-edit-form" onSubmit={saveExecutive}>
              <h3>Cuenta de acceso</h3>
              <label>Nombre completo<input name="full_name" defaultValue={(selected as ExecutiveOut).full_name} required maxLength={120} /></label>
              <label>Correo de acceso<input name="email" type="email" defaultValue={(selected as ExecutiveOut).email} required /></label>
              <label>Nombre visible<input name="display_name" defaultValue={(selected as ExecutiveOut).profile?.display_name ?? (selected as ExecutiveOut).full_name} required maxLength={120} /></label>
              <label>Cargo<input name="job_title" defaultValue={(selected as ExecutiveOut).profile?.job_title ?? ''} maxLength={120} /></label>
              <label>Experiencia<textarea name="experience" defaultValue={(selected as ExecutiveOut).profile?.experience ?? ''} /></label>
              <label>WhatsApp (E.164)<input name="whatsapp_e164" type="tel" pattern="^\+[1-9][0-9]{7,14}$" placeholder="+591..." defaultValue={(selected as ExecutiveOut).profile?.whatsapp_e164 ?? ''} /></label>
              <label>Correo público<input name="public_email" type="email" defaultValue={(selected as ExecutiveOut).profile?.public_email ?? ''} /></label>
              <label>Meta de ventas<input name="sales_goal" type="number" min="0" step="1" defaultValue={(selected as ExecutiveOut).profile?.sales_goal ?? ''} /></label>
              <label className="panel-check"><input type="checkbox" name="accepts_assignments" defaultChecked={(selected as ExecutiveOut).profile?.accepts_assignments ?? true} /> Recibir asignaciones</label>
              <button className="btn btn-primary" disabled={busy}>Guardar perfil</button>
            </form>
            <div className="panel-steps-actions">
              <button className="btn btn-secondary" type="button" disabled={busy} onClick={() => void resetExecutivePassword()}>Restablecer contraseña</button>
              {(selected as ExecutiveOut).status === 'bloqueado'
                ? <button className="btn btn-secondary" type="button" disabled={busy} onClick={() => void changeExecutiveStatus('unblock')}>Desbloquear</button>
                : (selected as ExecutiveOut).status === 'activo'
                  ? <button className="btn btn-secondary" type="button" disabled={busy} onClick={() => void changeExecutiveStatus('block')}>Bloquear</button>
                  : null}
              {(selected as ExecutiveOut).status !== 'inactivo' && <button className="btn btn-secondary" type="button" disabled={busy} onClick={() => void changeExecutiveStatus('deactivate')}>Desactivar</button>}
            </div>
            {issuedExecutivePassword && <p role="status">Contraseña nueva para entregar al ejecutivo: <code>{issuedExecutivePassword}</code></p>}
            <form className="panel-edit-form" onSubmit={(event) => {
              event.preventDefault();
              const target = Number(new FormData(event.currentTarget).get('target_executive'));
              if (target) void reassignExecutivePortfolio(selected as ExecutiveOut, target);
            }}>
              <h3>Reasignar cartera</h3>
              <p>Empresas a su nombre: {companies.filter((company) => company.owner_executive_id === (selected as ExecutiveOut).id).length}</p>
              <label>Ejecutivo destino<select name="target_executive" required defaultValue=""><option value="">Elegir ejecutivo</option>{executives.filter((row) => row.id !== (selected as ExecutiveOut).id).map((row) => <option key={row.id} value={row.id}>{row.profile?.display_name ?? row.full_name}</option>)}</select></label>
              <button className="btn btn-secondary" disabled={busy}>Reasignar cartera</button>
            </form>
          </> : 'legal_name' in selected ? <>
            <span className="section-tag">Empresa</span><h2>{(selected as Company).legal_name}</h2>
            <dl><dt>Seguimiento</dt><dd>{(selected as Company).seguimiento?.replaceAll('_', ' ') ?? 'Sin seguimiento'}</dd><dt>Origen</dt><dd>{(selected as Company).origin ?? '—'}</dd><dt>Ejecutivo</dt><dd>{(selected as Company).owner_executive_id ?? 'Sin asignar'}</dd></dl>
            {error && <p role="alert">{error}</p>}
            <div className="panel-steps-actions">
              <button
                type="button"
                className="btn btn-secondary"
                disabled={busy}
                onClick={() => inviteCompanies([(selected as Company).id])}
              >
                Invitar
              </button>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => {
                  setWizardCompany((selected as Company).id);
                  setTab('documentos');
                  setSelected(null);
                }}
              >
                Generar documento
              </button>
            </div>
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
                <label>Etapa del lead<select name="stage" defaultValue="descartado"><option value="descartado">Descartado</option><option value="negociacion">Negociación</option><option value="propuesta_enviada">Propuesta enviada</option><option value="interesado">Interesado</option><option value="contactado">Contactado</option><option value="nuevo">Nuevo</option></select></label>
                <button className="btn btn-secondary" disabled={busy}>Liberar stand</button>
              </form>
            </>}
            {/* `docs/03` §3.5 y `docs/05` §3.6: «Cancelar venta» es solo del administrador. */}
            {user.role === 'admin' && <form className="panel-edit-form" onSubmit={(event) => updateReservation(event, 'cancel')}>
              <h3>Cancelar {(selected as Reservation).status === 'vendido' ? 'venta' : 'reserva'}</h3>
              <label>Motivo<input name="reason" required maxLength={200} /></label>
              <label>Etapa del lead<select name="stage" defaultValue="descartado"><option value="descartado">Descartado</option><option value="negociacion">Negociación</option><option value="propuesta_enviada">Propuesta enviada</option><option value="interesado">Interesado</option><option value="contactado">Contactado</option><option value="nuevo">Nuevo</option></select></label>
              <button className="btn btn-secondary" disabled={busy}>Cancelar {(selected as Reservation).status === 'vendido' ? 'venta' : 'reserva'}</button>
            </form>}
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
      {creatingExecutive && user.role === 'admin' && <div className="panel-modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget && !busy) setCreatingExecutive(false); }}>
        <section className="panel-modal" role="dialog" aria-modal="true" aria-labelledby="new-executive-title">
          <button className="panel-modal-close" onClick={() => setCreatingExecutive(false)} aria-label="Cerrar">×</button>
          <span className="section-tag">Administrador</span><h2 id="new-executive-title">Crear ejecutivo</h2>
          {error && <p role="alert">{error}</p>}
          <form className="panel-edit-form" onSubmit={createExecutive}>
            <label>Nombre completo<input name="full_name" required maxLength={120} /></label>
            <label>Correo de acceso<input name="email" type="email" autoComplete="off" required /></label>
            <label>Contraseña que se entregará al ejecutivo<input name="password" type="password" autoComplete="new-password" minLength={8} maxLength={128} required /></label>
            <label>Nombre visible<input name="display_name" maxLength={120} /></label>
            <label>Cargo<input name="job_title" maxLength={120} /></label>
            <label>WhatsApp E.164<input name="whatsapp_e164" type="tel" pattern="^\+[1-9][0-9]{7,14}$" placeholder="+591…" /></label>
            <label>Correo público<input name="public_email" type="email" /></label>
            <label className="panel-check"><input type="checkbox" name="accepts_assignments" defaultChecked /> Recibir asignaciones</label>
            <button className="btn btn-primary" disabled={busy}>{busy ? 'Creando…' : 'Crear cuenta'}</button>
          </form>
        </section>
      </div>}
      {creatingDirectSale && user.role === 'admin' && <div className="panel-modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setCreatingDirectSale(false); }}>
        <section className="panel-modal" role="dialog" aria-modal="true">
          <button className="panel-modal-close" onClick={() => setCreatingDirectSale(false)} aria-label="Cerrar">×</button>
          <span className="section-tag">Administrador</span><h2>Registrar venta directa</h2>
          {error && <p role="alert">{error}</p>}
          <form className="panel-edit-form" onSubmit={createDirectSale}>
            <label>Empresa existente<select name="company_id" defaultValue=""><option value="">Selecciona empresa (o crea una nueva abajo)</option>{companies.map((company) => <option key={company.id} value={company.id}>{company.legal_name}</option>)}</select></label>
            <h3>Nueva empresa (opcional)</h3>
            <label>Razón social<input name="new_legal_name" maxLength={200} /></label>
            <label>País<input name="new_country" defaultValue="Bolivia" maxLength={60} /></label>
            <label>NIT<input name="new_tax_id" maxLength={40} /></label>
            <label>Rubro<select name="new_rubro_id" defaultValue=""><option value="">Sin rubro</option>{rubros.filter((item) => item.active).map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
            <label>Ejecutivo que cerró<select name="executive_id" required defaultValue=""><option value="">Selecciona ejecutivo</option>{executives.filter((item) => item.status === 'activo').map((item) => <option key={item.id} value={item.id}>{item.profile?.display_name ?? item.full_name}</option>)}</select></label>
            <h3>Stands disponibles</h3>
            {stands.filter((stand) => stand.enabled && stand.status === 'disponible').map((stand) => <div className="panel-line-row" key={stand.id}>
              <label className="panel-check">
                <input
                  type="checkbox"
                  name={`stand_${stand.id}`}
                  checked={stand.id in directSaleItems}
                  onChange={(event) => setDirectSaleItems((current) => {
                    const next = { ...current };
                    if (event.target.checked) next[stand.id] = next[stand.id] ?? null;
                    else delete next[stand.id];
                    return next;
                  })}
                /> {stand.code} · {stand.area_m2} m² · {stand.currency} {(Number(stand.area_m2) * Number(stand.price_per_m2)).toLocaleString('es-BO')}
              </label>
              <label>Paquete<select
                name={`package_${stand.id}`}
                value={directSaleItems[stand.id] ?? ''}
                disabled={!(stand.id in directSaleItems)}
                onChange={(event) => setDirectSaleItems((current) => ({ ...current, [stand.id]: event.target.value ? Number(event.target.value) : null }))}
              ><option value="">Básico</option>{packages.filter((item) => item.active).map((item) => <option key={item.id} value={item.id}>{item.name} · {item.currency} {item.price}</option>)}</select></label>
            </div>)}
            <p className="panel-note">Total calculado (el paquete incluye el stand y reemplaza su precio): <strong>{directSaleTotalCalc.toFixed(2)}</strong></p>
            <label>Monto total<input name="total_amount" type="number" min="0.01" step="0.01" value={directSaleTotal === '' ? directSaleTotalCalc.toFixed(2) : directSaleTotal} onChange={(event) => setDirectSaleTotal(event.target.value)} required /></label>
            {directSaleTotal !== '' && Number(directSaleTotal) !== directSaleTotalCalc && (
              <label>Motivo del ajuste del monto<input value={directSaleReason} onChange={(event) => setDirectSaleReason(event.target.value)} maxLength={200} required /></label>
            )}
            <label>Anticipo<input name="advance_amount" type="number" min="0" step="0.01" /></label>
            <label>Notas<textarea name="notes" maxLength={500} /></label>
            <button className="btn btn-primary" disabled={busy}>{busy ? 'Registrando…' : 'Confirmar venta'}</button>
          </form>
        </section>
      </div>}
      {creatingStand && user.role === 'admin' && <div className="panel-modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget && !busy) setCreatingStand(false); }}>
        <section className="panel-modal" role="dialog" aria-modal="true" aria-labelledby="new-stand-title">
          <button className="panel-modal-close" onClick={() => setCreatingStand(false)} aria-label="Cerrar">×</button>
          <span className="section-tag">Inventario</span><h2 id="new-stand-title">Crear stand</h2>
          {error && <p role="alert">{error}</p>}
          <form className="panel-edit-form" onSubmit={createStand}>
            <label>Código<input name="code" required maxLength={20} /></label>
            <label>Zona<select name="zone_id" required defaultValue=""><option value="">Selecciona zona</option>{zones.map((zone) => <option key={zone.id} value={zone.id}>{zone.name}</option>)}</select></label>
            <label>Ubicación visible<input name="location_label" maxLength={120} /></label>
            <label>Tipo<select name="type" required defaultValue="interior"><option value="interior">Interior</option><option value="exterior">Exterior</option></select></label>
            <label>Área (m²)<input name="area_m2" type="number" min="0.01" step="0.01" defaultValue="9" required /></label>
            <label>Precio por m²<input name="price_per_m2" type="number" min="0" step="0.01" required /></label>
            <label>Referencia del plano (map_ref)<input name="map_ref" required maxLength={60} /></label>
            <label>Notas<textarea name="notes" /></label>
            <button className="btn btn-primary" disabled={busy}>{busy ? 'Creando…' : 'Crear stand'}</button>
          </form>
        </section>
      </div>}
      {bulkPricing && user.role === 'admin' && <div className="panel-modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget && !busy) setBulkPricing(false); }}>
        <section className="panel-modal" role="dialog" aria-modal="true" aria-labelledby="bulk-price-title">
          <button className="panel-modal-close" onClick={() => setBulkPricing(false)} aria-label="Cerrar">×</button>
          <span className="section-tag">Inventario</span><h2 id="bulk-price-title">Ajustar precio masivo</h2>
          {error && <p role="alert">{error}</p>}
          <form className="panel-edit-form" onSubmit={applyBulkPrice}>
            <p>Se aplica sobre la selección indicada y se pide confirmación con la vista previa.</p>
            <label>Precio por m²<input name="price_per_m2" type="number" min="0.01" step="0.01" required /></label>
            <label>Zona (opcional)<select name="zone_id" defaultValue=""><option value="">Todas las zonas</option>{zones.map((zone) => <option key={zone.id} value={zone.id}>{zone.name}</option>)}</select></label>
            <label>Tipo (opcional)<select name="type" defaultValue=""><option value="">Todos los tipos</option><option value="interior">Interior</option><option value="exterior">Exterior</option></select></label>
            <button className="btn btn-primary" disabled={busy}>{busy ? 'Aplicando…' : 'Revisar y aplicar'}</button>
          </form>
        </section>
      </div>}
      {creatingPackage && user.role === 'admin' && <div className="panel-modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget && !busy) setCreatingPackage(false); }}>
        <section className="panel-modal" role="dialog" aria-modal="true" aria-labelledby="new-package-title">
          <button className="panel-modal-close" onClick={() => setCreatingPackage(false)} aria-label="Cerrar">×</button>
          <span className="section-tag">Paquete comercial</span><h2 id="new-package-title">Crear paquete</h2>
          {error && <p role="alert">{error}</p>}
          <form className="panel-edit-form" onSubmit={createPackage}>
            <label>Nombre<input name="name" required maxLength={80} /></label>
            <label>Descripción<textarea name="description" /></label>
            <label>Precio por stand<input name="price" type="number" min="0" step="0.01" required /></label>
            <label>Moneda<input name="currency" defaultValue="$us" required maxLength={8} /></label>
            <label>Beneficios (uno por línea)<textarea name="benefits" rows={6} /></label>
            <label>Aplica a<select name="applies_to" defaultValue="ambos"><option value="ambos">Interior y exterior</option><option value="interior">Interior</option><option value="exterior">Exterior</option></select></label>
            <label>Orden<input name="sort_order" type="number" min="0" step="1" defaultValue="0" /></label>
            <label className="panel-check"><input type="checkbox" name="active" defaultChecked /> Activo</label>
            <button className="btn btn-primary" disabled={busy}>{busy ? 'Creando…' : 'Crear paquete'}</button>
          </form>
        </section>
      </div>}
    </main>
  );
}
