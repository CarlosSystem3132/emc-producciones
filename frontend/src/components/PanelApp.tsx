import { useEffect, useState } from 'react';
import type { SubmitEvent } from 'react';
import { apiGet, apiPatch, apiPost, apiPut, apiUpload, ApiError, fetchAllPages, restoreSession, setAccessToken } from '../lib/api';
import type { Activity, AuditEntry, Company, CompanyCreateResult, Contact, DashboardData, ExecutiveHome, ExecutiveOut, FileUploadOut, GlobalSearchResult, InviteResult, Lead, LeadItem, NotificationItem, OutboundMessageOut, Package, Reservation, Rubro, Stand, StandEvent, TokenResponse, UserOut, Zone } from '../lib/types';
import { countdownTo, downloadBlob, formatDate, formatDateTime, formatMoney, holdRemainingText, reservationStatusLabel, toCsv, ACTIVITY_TYPE_LABELS, ACTIVITY_TYPE_OPTIONS, LEAD_STAGE_OPTIONS, LEAD_STAGE_RELEASE_OPTIONS, SEGUIMIENTO_LABELS, SEGUIMIENTO_ORDER, STAND_STATUS_LABELS, standDisplayStatus, standStatusClass, OUTBOUND_KIND_LABELS, OUTBOUND_STATUS_LABELS, INFORMATIVE_LABELS, INFORMATIVE_ORDER, SALE_STATE_LABELS, saleStateClass } from '../lib/format';
import DocumentsPanel from './DocumentsPanel';
import DuplicatesPanel from './DuplicatesPanel';
import ImportApprovalPanel from './ImportApprovalPanel';
import ChatFaqPanel from './ChatFaqPanel';
import ImportCompaniesPanel from './ImportCompaniesPanel';
import NotificationsBell, { notificationLabel } from './NotificationsBell';
import OutboundPanel from './OutboundPanel';
import ReportsPanel from './ReportsPanel';
import SettingsPanel from './SettingsPanel';
import AuditPanel from './AuditPanel';
import StandMap from './StandMap';
import TemplatesPanel from './TemplatesPanel';
import SalesAgentsPanel from './SalesAgentsPanel';
import GlobalSearch from './GlobalSearch';
import { PANEL_TEXT } from '../lib/panelText';

type PanelTab = keyof typeof PANEL_TEXT.tabs;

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
  const [importOpen, setImportOpen] = useState(false);
  const [reviewingImports, setReviewingImports] = useState(false);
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
  /** Filtros en chips de Empresas (`docs/03` §3.2) y vista lista/tablero. */
  const [companyView, setCompanyView] = useState<'lista' | 'tablero'>('lista');
  const [companyCursorStack, setCompanyCursorStack] = useState<number[]>([0]);
  const [execFilter, setExecFilter] = useState('');
  const [rubroFilter, setRubroFilter] = useState('');
  const [countryFilter, setCountryFilter] = useState('');
  const [originFilter, setOriginFilter] = useState('');
  const [contactFilter, setContactFilter] = useState('');
  const [noContactFilter, setNoContactFilter] = useState('');
  const [bulkNoContactOpen, setBulkNoContactOpen] = useState(false);
  /** Ventana de la empresa (`docs/03` §3.2 y §4.2): pestañas y datos de apoyo. */
  const [companyTab, setCompanyTab] = useState<'resumen' | 'seguimiento' | 'stands' | 'documentos' | 'envios' | 'historial'>('resumen');
  const [companyContacts, setCompanyContacts] = useState<Contact[]>([]);
  const [companyOutbound, setCompanyOutbound] = useState<OutboundMessageOut[]>([]);
  const [companyHistory, setCompanyHistory] = useState<AuditEntry[]>([]);
  const [leadActivities, setLeadActivities] = useState<Activity[]>([]);

  /** «Línea de tiempo» de la oportunidad abierta (`docs/03` §3.2). */
  useEffect(() => {
    if (!selected || !('stage' in selected) || !('code' in selected)) { setLeadActivities([]); return; }
    const lead = selected as Lead;
    if (!user) return;
    const prefix = user.role === 'admin' ? '/v1/admin' : '/v1/exec';
    apiGet<{ items: Activity[] }>(`${prefix}/leads/${lead.id}/activities?limit=50`, { auth: true })
      .then((page) => setLeadActivities(page.items))
      .catch(() => setLeadActivities([]));
  }, [selected, user]);
  /** Reportes (`docs/03` §3.11): filtro de ejecutivo («Ver desempeño»). */
  const [reportExecutiveId, setReportExecutiveId] = useState<number | null>(null);
  /** Inicio (`docs/03` §3.1): filtro de fechas de ventas. */
  const [dashSince, setDashSince] = useState('');
  const [dashUntil, setDashUntil] = useState('');
  /** Paquetes (`docs/03` §3.4): «Reordenar» con arrastre. */
  const [dragPackageId, setDragPackageId] = useState<number | null>(null);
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
  const [standClock, setStandClock] = useState(() => Date.now());
  const [activeModalElement, setActiveModalElement] = useState<HTMLElement | null>(null);

  useEffect(() => {
    const observer = new MutationObserver(() => {
      const dialog = document.querySelector<HTMLElement>('.panel-modal-backdrop [role="dialog"][aria-modal="true"]');
      if (dialog && !dialog.hasAttribute('aria-label') && !dialog.hasAttribute('aria-labelledby')) {
        const title = dialog.querySelector<HTMLElement>('h1, h2');
        if (title) {
          if (!title.id) title.id = `panel-dialog-title-${Date.now()}`;
          dialog.setAttribute('aria-labelledby', title.id);
        }
      }
      if (dialog !== activeModalElement) setActiveModalElement(dialog);
    });
    observer.observe(document.body, { childList: true, subtree: true });
    return () => observer.disconnect();
  }, [activeModalElement]);

  useEffect(() => {
    if (!activeModalElement) return undefined;
    const previousFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const focusable = () => [...activeModalElement.querySelectorAll<HTMLElement>(
      'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
    )].filter((element) => element.getAttribute('aria-hidden') !== 'true' && element.getClientRects().length > 0);
    const initial = focusable()[0];
    initial?.focus();
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        const close = activeModalElement.querySelector<HTMLButtonElement>('[aria-label="Cerrar"]');
        if (close) { event.preventDefault(); close.click(); }
        return;
      }
      if (event.key !== 'Tab') return;
      const elements = focusable();
      if (!elements.length) { event.preventDefault(); activeModalElement.tabIndex = -1; activeModalElement.focus(); return; }
      const first = elements[0];
      const last = elements[elements.length - 1];
      if (event.shiftKey && (document.activeElement === first || !activeModalElement.contains(document.activeElement))) {
        event.preventDefault(); last.focus();
      } else if (!event.shiftKey && (document.activeElement === last || !activeModalElement.contains(document.activeElement))) {
        event.preventDefault(); first.focus();
      }
    };
    document.addEventListener('keydown', onKeyDown, true);
    return () => {
      document.removeEventListener('keydown', onKeyDown, true);
      if (previousFocus?.isConnected) previousFocus.focus();
    };
  }, [activeModalElement]);

  // El cajón del menú móvil se cierra con Escape (accesibilidad, `docs/informes` UI-06).
  useEffect(() => {
    if (!menuOpen) return undefined;
    const onKey = (event: KeyboardEvent) => { if (event.key === 'Escape') setMenuOpen(false); };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [menuOpen]);

  useEffect(() => {
    if (!selected || !('zone_id' in selected) || selected.status !== 'bloqueado_temporal') return undefined;
    setStandClock(Date.now());
    const timer = window.setInterval(() => setStandClock(Date.now()), 1000);
    return () => window.clearInterval(timer);
  }, [selected && 'zone_id' in selected ? selected.id : null, selected && 'zone_id' in selected ? selected.status : null]);

  useEffect(() => {
    setCompanyCursorStack([0]);
  }, [stageFilter, execFilter, rubroFilter, countryFilter, originFilter, contactFilter, noContactFilter]);

  async function loadDashboard(sinceValue = dashSince, untilValue = dashUntil, currentUser: UserOut | null = user) {
    if (currentUser?.role !== 'admin') return;
    try {
      const params = new URLSearchParams();
      if (sinceValue) params.set('since', `${sinceValue}T00:00:00Z`);
      if (untilValue) params.set('until', `${untilValue}T23:59:59Z`);
      const query = params.toString();
      setSummary(await apiGet<DashboardData>(`/v1/admin/dashboard${query ? `?${query}` : ''}`, { auth: true }));
    } catch {
      // El panel sigue funcionando con los datos ya cargados.
    }
  }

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
        await loadDashboard('', '', current);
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

  async function login(event: SubmitEvent<HTMLFormElement>) {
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

  async function saveStand(event: SubmitEvent<HTMLFormElement>) {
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

  async function savePackage(event: SubmitEvent<HTMLFormElement>) {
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

  async function saveCompany(event: SubmitEvent<HTMLFormElement>) {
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

  async function createCompany(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!user) return;
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError('');
    try {
      const created = await apiPost<CompanyCreateResult>(`${user.role === 'admin' ? '/v1/admin' : '/v1/exec'}/companies`, {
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
      openCompany(created);
      // `docs/03` §4.2: si la empresa ya existe, el duplicado va a revisión del administrador.
      if (created.duplicate_candidates?.length) {
        setNotice('Posible duplicado enviado a revisión del administrador.');
      }
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo crear la empresa.');
    } finally {
      setBusy(false);
    }
  }

  async function saveExecutive(event: SubmitEvent<HTMLFormElement>) {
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

  async function createExecutive(event: SubmitEvent<HTMLFormElement>) {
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

  async function changeStandStatus(event: SubmitEvent<HTMLFormElement>) {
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

  async function saveActivity(event: SubmitEvent<HTMLFormElement>) {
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

  /** «Reasignar» una oportunidad (`docs/03` §3.2, solo administrador). */
  async function reassignLead(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!user || user.role !== 'admin' || !selected || !('stage' in selected) || !('code' in selected)) return;
    const lead = selected as Lead;
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError('');
    try {
      const updated = await apiPost<Lead>(`/v1/admin/leads/${lead.id}/reassign`, {
        executive_id: Number(form.get('executive_id')) || null,
      }, { auth: true });
      setLeads((rows) => rows.map((row) => row.id === updated.id ? updated : row));
      setSelected(updated);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo reasignar la oportunidad.');
    } finally {
      setBusy(false);
    }
  }

  async function changeLeadStage(event: SubmitEvent<HTMLFormElement>) {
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

  async function updateReservation(
    event: SubmitEvent<HTMLFormElement> | null,
    action: 'sell' | 'release' | 'cancel' | 'start' | 'confirm' | 'extend',
  ) {
    event?.preventDefault();
    if (!user || !selected || !('stand_id' in selected) || !('status' in selected)) return;
    const reservation = selected as Reservation;
    const form = event ? new FormData(event.currentTarget) : new FormData();
    const confirmText = action === 'sell'
      ? '¿Confirmar la venta de este stand?'
      : action === 'cancel'
        ? '¿Cancelar esta venta/reserva? El stand volverá a estar disponible.'
        : action === 'start'
          ? '¿Iniciar la negociación? El bloqueo inicial se detiene y comienza el plazo configurado.'
          : action === 'confirm'
            ? '¿Confirmar la reserva? El cliente aceptó formalmente y el plazo de negociación deja de correr.'
            : action === 'extend'
              ? '¿Extender el plazo de negociación? Queda registrado con motivo y auditoría.'
              : '¿Liberar esta reserva?';
    if (!window.confirm(confirmText)) return;
    setBusy(true);
    setError('');
    try {
      const prefix = user.role === 'admin' ? '/v1/admin' : '/v1/exec';
      if (action === 'sell') {
        // `docs/03` §3.5.1 y §4.3: comprobante (PDF/imagen) y contrato (PDF) a R2 (`docs/08`).
        const proofFile = form.get('proof_file');
        const contractFile = form.get('contract_file');
        let proofKey = String(form.get('proof_key') ?? '').trim() || null;
        let contractKey = String(form.get('contract_key') ?? '').trim() || null;
        if (proofFile instanceof File && proofFile.size > 0) {
          proofKey = (await apiUpload<FileUploadOut>(`${prefix}/files`, proofFile, { purpose: 'comprobante' })).key;
        }
        if (contractFile instanceof File && contractFile.size > 0) {
          contractKey = (await apiUpload<FileUploadOut>(`${prefix}/files`, contractFile, { purpose: 'contrato' })).key;
        }
        await apiPost(`${prefix}/reservations/${reservation.id}/sell`, {
          total_amount: Number(form.get('total_amount')),
          advance_amount: String(form.get('advance_amount') ?? '') ? Number(form.get('advance_amount')) : null,
          // `docs/03` §4.3: moneda y comprobante (obligatorio con anticipo).
          currency: String(form.get('currency') ?? '').trim() || null,
          proof_key: proofKey,
          contract_key: contractKey,
          // `docs/03` §4.3: el monto es editable con motivo (queda en las notas).
          notes: [
            String(form.get('notes') ?? '').trim(),
            String(form.get('adjust_reason') ?? '').trim() ? `Monto ajustado: ${String(form.get('adjust_reason')).trim()}` : '',
          ].filter(Boolean).join(' · ') || null,
        }, { auth: true });
      } else if (action === 'start') {
        // `docs/05` §2.3.5 (EMC-007): detiene el bloqueo inicial y abre el plazo configurado.
        await apiPost(`${prefix}/reservations/${reservation.id}/start-negotiation`, undefined, { auth: true });
      } else if (action === 'confirm') {
        // `docs/05` §2.3.6 (EMC-020): el cliente confirmó; el plazo deja de correr.
        await apiPost(`${prefix}/reservations/${reservation.id}/confirm`, undefined, { auth: true });
      } else if (action === 'extend') {
        // `docs/03` §6.1 (EMC-018): solo administrador, con motivo y nuevo vencimiento.
        await apiPost(`/v1/admin/reservations/${reservation.id}/extend-negotiation`, {
          reason: String(form.get('reason') ?? '').trim(),
          new_expires_at: new Date(String(form.get('new_expires_at'))).toISOString(),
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

  async function createDirectSale(event: SubmitEvent<HTMLFormElement>) {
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
      // `docs/03` §3.5.1: comprobante (PDF/imagen) y contrato firmado (PDF) a R2.
      const proofFile = form.get('proof_file');
      const contractFile = form.get('contract_file');
      let proofKey: string | null = null;
      let contractKey: string | null = null;
      if (proofFile instanceof File && proofFile.size > 0) {
        proofKey = (await apiUpload<FileUploadOut>('/v1/admin/files', proofFile, { purpose: 'comprobante' })).key;
      }
      if (contractFile instanceof File && contractFile.size > 0) {
        contractKey = (await apiUpload<FileUploadOut>('/v1/admin/files', contractFile, { purpose: 'contrato' })).key;
      }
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
        // `docs/03` §3.5.1: moneda y fecha de la venta.
        currency: String(form.get('currency') ?? '').trim() || null,
        sale_date: String(form.get('sale_date') ?? '') ? new Date(`${String(form.get('sale_date'))}T12:00:00`).toISOString() : null,
        proof_key: proofKey,
        contract_key: contractKey,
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

  /** `docs/03` §3.2, `docs/06` AF-09: acción masiva «Marcar No contactar» (con motivo). */
  async function bulkDoNotContact(reason: string) {
    if (!selectedCompanies.length) return;
    setBusy(true); setError('');
    try {
      const prefix = user?.role === 'admin' ? '/v1/admin' : '/v1/exec';
      const result = await apiPost<{ marked: number }>(
        `${prefix}/companies/bulk-do-not-contact`,
        { company_ids: selectedCompanies, reason: reason.trim() || null },
        { auth: true },
      );
      setNotice(`Marcadas «No contactar»: ${result.marked}. Entraron a la lista de exclusión y se cancelaron sus envíos pendientes.`);
      setSelectedCompanies([]);
      setBulkNoContactOpen(false);
      await loadPanel(user!);
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudieron marcar las empresas.');
    } finally { setBusy(false); }
  }

  /** `docs/06` AF-09: «Marcar No contactar» individual con motivo (`docs/03` §4.2). */
  async function markCompanyDoNotContact(company: Company, reason: string) {
    if (!user || !window.confirm(`¿Marcar «No contactar» a ${company.legal_name}? Entrará a la lista de exclusión.`)) return;
    setBusy(true); setError('');
    try {
      const prefix = user.role === 'admin' ? '/v1/admin' : '/v1/exec';
      await apiPost(`${prefix}/companies/${company.id}/do-not-contact`, { reason: reason.trim() || null }, { auth: true });
      setNotice('Empresa marcada «No contactar».');
      await loadPanel(user);
    } catch (reason2) {
      setError(reason2 instanceof ApiError ? reason2.translation.message : 'No se pudo marcar la empresa.');
    } finally { setBusy(false); }
  }

  /** «Contacté por WhatsApp» (`docs/03` §3.2 y §4.2): marca el primer contacto. */
  async function markFirstContact(lead: Lead) {
    if (!user) return;
    setBusy(true); setError('');
    try {
      const prefix = user.role === 'admin' ? '/v1/admin' : '/v1/exec';
      const updated = await apiPost<Lead>(`${prefix}/leads/${lead.id}/first-contact`, undefined, { auth: true });
      setLeads((rows) => rows.map((row) => row.id === updated.id ? updated : row));
      setNotice('Primer contacto registrado.');
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo registrar el primer contacto.');
    } finally { setBusy(false); }
  }

  /** Abre la ventana de la empresa con sus pestañas (`docs/03` §3.2, §4.2). */
  function openCompanyById(companyId: number) {
    const found = companies.find((item) => item.id === companyId);
    if (found) openCompany(found);
  }

  function openCompany(company: Company) {
    setError('');
    setCompanyTab('resumen');
    setCompanyContacts([]);
    setCompanyOutbound([]);
    setCompanyHistory([]);
    setSelected(company);
  }

  function openSearchResult(result: GlobalSearchResult) {
    setError('');
    if (result.kind === 'stand' && result.stand_id) {
      const stand = stands.find((row) => row.id === result.stand_id);
      if (stand) { setTab('stands'); setSelected(stand); }
      return;
    }
    if (result.kind === 'lead' && result.lead_id) {
      const lead = leads.find((row) => row.id === result.lead_id);
      if (lead) { setTab('oportunidades'); setSelected(lead); }
      return;
    }
    const company = companies.find((row) => row.id === result.company_id);
    if (company) {
      setTab('empresas');
      openCompany(company);
      if (result.kind === 'contact') {
        setCompanyTab('seguimiento');
        void loadCompanyTab(company.id, 'seguimiento');
      }
    }
  }

  function openAlert(item: NotificationItem) {
    const payload = item.payload ?? {};
    const numberValue = (...values: unknown[]): number | null => {
      for (const value of values) {
        const parsed = typeof value === 'number' ? value : Number(value);
        if (Number.isInteger(parsed) && parsed > 0) return parsed;
      }
      return null;
    };
    const companyId = numberValue(payload.company_id);
    const leadRef = payload.lead_id ?? payload.lead;
    const leadId = numberValue(payload.lead_id, typeof leadRef === 'number' ? leadRef : null);
    const lead = leads.find((row) => (leadId !== null && row.id === leadId) || (typeof leadRef === 'string' && row.code === leadRef));
    const standRef = payload.stand_id ?? payload.stand;
    const standId = numberValue(payload.stand_id, typeof standRef === 'number' ? standRef : null);
    const stand = stands.find((row) => (standId !== null && row.id === standId) || (typeof standRef === 'string' && row.code === standRef));
    const reservationId = numberValue(payload.reservation_id);
    const reservation = reservationId === null ? undefined : reservations.find((row) => row.id === reservationId);

    if (stand) { setTab('stands'); setSelected(stand); return; }
    if (reservation) { setTab('reservas'); setSelected(reservation); return; }
    if (lead) { setTab('oportunidades'); setSelected(lead); return; }
    const company = companyId === null ? undefined : companies.find((row) => row.id === companyId);
    if (company) { setTab('empresas'); openCompany(company); return; }
    if (item.kind.includes('envio') || item.kind.includes('cuenta') || item.kind === 'alerta_sistema') { setTab(user?.role === 'admin' ? 'envios' : 'inicio'); return; }
    if (item.kind.includes('duplicado')) { setTab(user?.role === 'admin' ? 'duplicados' : 'empresas'); return; }
    if (item.kind.includes('reasignacion') || item.kind.includes('asignacion')) { setTab(user?.role === 'admin' ? 'ejecutivos' : 'empresas'); return; }
    setTab(item.kind.includes('stand') || item.kind.includes('bloqueo') ? 'stands' : 'empresas');
  }

  /** Carga los datos de la pestaña activa de la ventana de la empresa. */
  async function loadCompanyTab(companyId: number, tab: typeof companyTab) {
    if (!user) return;
    const prefix = user.role === 'admin' ? '/v1/admin' : '/v1/exec';
    try {
      if (tab === 'seguimiento') {
        const page = await apiGet<{ items: Contact[] }>(`${prefix}/companies/${companyId}/contacts`, { auth: true });
        setCompanyContacts(page.items);
      } else if (tab === 'envios') {
        const page = user.role === 'admin'
          ? await apiGet<{ items: OutboundMessageOut[] }>(`/v1/admin/outbound?company_id=${companyId}&limit=50`, { auth: true })
          : await apiGet<{ items: OutboundMessageOut[] }>(`/v1/exec/companies/${companyId}/outbound`, { auth: true });
        setCompanyOutbound(page.items);
      } else if (tab === 'historial') {
        const page = await apiGet<{ items: AuditEntry[] }>(`${prefix}/companies/${companyId}/history`, { auth: true });
        setCompanyHistory(page.items);
      }
    } catch {
      if (tab === 'seguimiento') setCompanyContacts([]);
      if (tab === 'envios') setCompanyOutbound([]);
      if (tab === 'historial') setCompanyHistory([]);
    }
  }

  /** «Reservar para un cliente» (`docs/03` §4.3 y `docs/05` §2.4). */
  async function reserveForClient(event: SubmitEvent<HTMLFormElement>, standId: number) {
    event.preventDefault();
    if (!user) return;
    const form = new FormData(event.currentTarget);
    setBusy(true); setError('');
    try {
      const created = await apiPost<Reservation>(`/v1/exec/stands/${standId}/reserve`, {
        lead_id: Number(form.get('lead_id')),
        package_id: Number(form.get('package_id')) || null,
      }, { auth: true });
      setReservations((rows) => [created, ...rows]);
      await loadPanel(user);
      setNotice('Stand reservado para el cliente.');
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo reservar el stand.');
    } finally { setBusy(false); }
  }

  /** Cambia el stand de una línea de la oportunidad por otro disponible.
   *  El nuevo pasa a Reservado y el anterior a Disponible. */
  async function changeLeadItemStand(event: SubmitEvent<HTMLFormElement>, leadId: number, itemId: number) {
    event.preventDefault();
    if (!user) return;
    const form = new FormData(event.currentTarget);
    const toStandId = Number(form.get('to_stand_id'));
    if (!toStandId) { setError('Elige el stand nuevo.'); return; }
    setBusy(true); setError('');
    try {
      const prefix = user.role === 'admin' ? '/v1/admin' : '/v1/exec';
      const updated = await apiPost<Lead>(`${prefix}/leads/${leadId}/change-stand`, {
        item_id: itemId,
        to_stand_id: toStandId,
        package_id: Number(form.get('package_id')) || null,
      }, { auth: true });
      setLeads((rows) => rows.map((row) => row.id === updated.id ? updated : row));
      await loadPanel(user);
      setNotice('Stand cambiado. El nuevo quedó reservado y el anterior disponible.');
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo cambiar el stand.');
    } finally { setBusy(false); }
  }

  /** Agrega un stand disponible a la oportunidad (queda Reservado). */
  async function addLeadItemStand(event: SubmitEvent<HTMLFormElement>, leadId: number) {
    event.preventDefault();
    if (!user) return;
    const form = new FormData(event.currentTarget);
    const standId = Number(form.get('stand_id'));
    if (!standId) { setError('Elige el stand a agregar.'); return; }
    setBusy(true); setError('');
    try {
      const prefix = user.role === 'admin' ? '/v1/admin' : '/v1/exec';
      const updated = await apiPost<Lead>(`${prefix}/leads/${leadId}/add-stand`, {
        stand_id: standId,
        package_id: Number(form.get('package_id')) || null,
      }, { auth: true });
      setLeads((rows) => rows.map((row) => row.id === updated.id ? updated : row));
      await loadPanel(user);
      setNotice('Stand agregado a la reserva.');
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo agregar el stand.');
    } finally { setBusy(false); }
  }

  /** `docs/03` §3.4: «Reordenar» paquetes (arrastre o flechas). */
  async function movePackage(draggedId: number, targetIndex: number) {
    const ordered = [...packages].sort((a, b) => a.sort_order - b.sort_order);
    const fromIndex = ordered.findIndex((item) => item.id === draggedId);
    if (fromIndex < 0 || targetIndex < 0 || fromIndex === targetIndex) return;
    const next = [...ordered];
    const [moved] = next.splice(fromIndex, 1);
    next.splice(targetIndex, 0, moved);
    setPackages(next.map((item, index) => ({ ...item, sort_order: index })));
    setBusy(true); setError('');
    try {
      const response = await apiPost<{ items: Package[] }>(
        '/v1/admin/packages/reorder',
        { order: next.map((item) => item.id) },
        { auth: true },
      );
      setPackages((rows) => rows.map((row) => response.items.find((item) => item.id === row.id) ?? row));
      setNotice('Orden de paquetes actualizado.');
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo reordenar los paquetes.');
      await loadPanel(user!);
    } finally { setBusy(false); }
  }

  /** `docs/03` §3.4: «Archivar» en lugar de eliminar un paquete. */
  async function archivePackage(pkg: Package) {
    if (!window.confirm(`¿Archivar el paquete ${pkg.name}? Dejará de ofrecerse en el sitio y puede reactivarse.`)) return;
    setBusy(true); setError('');
    try {
      const updated = await apiPatch<Package>(`/v1/admin/packages/${pkg.id}`, { active: false }, { auth: true });
      setPackages((rows) => rows.map((row) => row.id === updated.id ? updated : row));
      setSelected(updated);
      setNotice('Paquete archivado.');
    } catch (reason) {
      setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo archivar el paquete.');
    } finally { setBusy(false); }
  }

  /** `docs/03` §3.3: crear un stand en el inventario. */
  async function createStand(event: SubmitEvent<HTMLFormElement>) {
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
  async function applyBulkPrice(event: SubmitEvent<HTMLFormElement>) {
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
  async function createPackage(event: SubmitEvent<HTMLFormElement>) {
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

  async function saveSelfProfile(event: SubmitEvent<HTMLFormElement>) {
    event.preventDefault();
    if (user?.role !== 'ejecutivo') return;
    const form = new FormData(event.currentTarget);
    setBusy(true); setError(''); setNotice('');
    try {
      // `docs/03` §4.5: foto de perfil como archivo (R2, `docs/08`); si no se
      // adjunta, se conserva la referencia guardada.
      const avatarFile = form.get('avatar_file');
      let avatarKey = selfProfile?.profile?.avatar_key ?? null;
      if (avatarFile instanceof File && avatarFile.size > 0) {
        avatarKey = (await apiUpload<FileUploadOut>('/v1/exec/files', avatarFile, { purpose: 'avatar' })).key;
      }
      const updated = await apiPut<ExecutiveOut>('/v1/exec/profile', {
        display_name: String(form.get('display_name') ?? '').trim() || null,
        job_title: String(form.get('job_title') ?? '').trim() || null,
        experience: String(form.get('experience') ?? '').trim() || null,
        public_email: String(form.get('public_email') ?? '').trim() || null,
        avatar_key: avatarKey,
      }, { auth: true });
      setSelfProfile(updated); setNotice('Perfil actualizado.');
    } catch (reason) { setError(reason instanceof ApiError ? reason.translation.message : 'No se pudo guardar el perfil.'); }
    finally { setBusy(false); }
  }

  async function changePassword(event: SubmitEvent<HTMLFormElement>) {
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

  async function requestRecovery(event: SubmitEvent<HTMLFormElement>) {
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

  async function applyResetToken(event: SubmitEvent<HTMLFormElement>) {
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

  /** Estands (líneas) de una oportunidad, en lenguaje claro, con acciones de
   *  cambiar / agregar stand cuando la oportunidad sigue en negociación. */
  const renderLeadStands = (lead: Lead, showActions: boolean) => {
    const items = lead.items ?? [];
    const editable = (item: LeadItem) =>
      showActions && !['vendido', 'descartado'].includes(lead.stage) && item.stand_status !== 'vendido';
    return (
      <div className="panel-list">
        {items.map((item) => (
          <article key={item.id}>
            <strong>Stand {item.stand_code ?? `#${item.stand_id}`}</strong>
            <span>{item.stand_location ?? 'Ubicación no definida'}{item.package_name ? ` · ${item.package_name}` : ' · Beneficios básicos'}</span>
            <small>
              <span className={standStatusClass(item.stand_status)}>{standDisplayStatus(item.stand_status, item.stand_hold_expires_at)}</span>
              {item.final_price ? ` · ${stands.find((s) => s.id === item.stand_id)?.currency ?? '$us'} ${item.final_price}` : ''}
            </small>
            {editable(item) && (
              <form className="panel-line-row" onSubmit={(event) => void changeLeadItemStand(event, lead.id, item.id)}>
                <label>Cambiar a
                  <select name="to_stand_id" defaultValue="">
                    <option value="">Elegir stand disponible</option>
                    {stands.filter((s) => s.enabled && s.status === 'disponible' && s.id !== item.stand_id).map((s) => <option key={s.id} value={s.id}>{s.code} · {s.location_label ?? s.type}</option>)}
                  </select>
                </label>
                <button className="btn btn-secondary" disabled={busy}>Cambiar stand</button>
              </form>
            )}
          </article>
        ))}
        {items.length === 0 && <p>Esta oportunidad todavía no tiene stands.</p>}
        {showActions && !['vendido', 'descartado'].includes(lead.stage) && (
          <form className="panel-line-row" onSubmit={(event) => void addLeadItemStand(event, lead.id)}>
            <h4>Agregar otro stand a la reserva</h4>
            <label>Stand disponible
              <select name="stand_id" defaultValue="">
                <option value="">Elegir stand</option>
                {stands.filter((s) => s.enabled && s.status === 'disponible' && !items.some((it) => it.stand_id === s.id)).map((s) => <option key={s.id} value={s.id}>{s.code} · {s.location_label ?? s.type}</option>)}
              </select>
            </label>
            <label>Paquete
              <select name="package_id" defaultValue=""><option value="">Beneficios básicos</option>{packages.filter((p) => p.active).map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}</select>
            </label>
            <button className="btn btn-primary" disabled={busy}>Agregar stand</button>
          </form>
        )}
      </div>
    );
  };
  const held = stands.filter((stand) => stand.status === 'bloqueado_temporal').length;
  const sold = stands.filter((stand) => stand.status === 'vendido').length;
  // `docs/01`: la ocupación se mide sobre los stands (`reservado` + `vendido`); el
  // estado `reservado` del stand incluye las negociaciones en curso (`docs/04` §7.5).
  const reserved = stands.filter((stand) => stand.status === 'reservado').length;
  const occupied = reserved + sold;
  const activeReservations = reservations.filter((reservation) =>
    ['bloqueo_temporal', 'en_negociacion', 'reservado'].includes(reservation.status));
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
    return totals.size ? [...totals].map(([currency, amount]) => formatMoney(amount, currency)).join(' · ') : '0';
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
    return stamps.length ? formatDate(new Date(Math.max(...stamps)).toISOString()) : '—';
  };
  /** Nombre de la empresa por su ID; nunca el número (`docs/03` §3.2). */
  const companyNameOf = (companyId: number | null | undefined) => {
    if (!companyId) return '—';
    return companies.find((item) => item.id === companyId)?.legal_name ?? `Empresa #${companyId}`;
  };
  /** Nombre visible de un usuario por su ID; nunca el número (`docs/03`). */
  const executiveLabel = (userId: number | null | undefined) => {
    if (!userId) return 'Sin ejecutivo';
    const found = executives.find((item) => item.id === userId);
    if (found) return found.profile?.display_name ?? found.full_name;
    return user && user.id === userId ? user.full_name : `Ejecutivo #${userId}`;
  };
  /** Nombre del ejecutivo propietario (`docs/03` §3.2: columna «Ejecutivo»). */
  const executiveNameOf = (company: Company) => executiveLabel(company.owner_executive_id);
  /** E3: el ejecutivo efectivo de una oportunidad/reserva cae al propietario de la
   *  empresa para que Empresas, Oportunidades, Reservas y Ventas coincidan. */
  const ownerExecutiveOf = (companyId: number | null | undefined) =>
    companies.find((c) => c.id === companyId)?.owner_executive_id ?? null;
  const effectiveExecutiveOfLead = (lead: Lead) =>
    lead.executive_id ?? ownerExecutiveOf(lead.company_id);
  const effectiveExecutiveOfReservation = (reservation: Reservation) => {
    if (reservation.executive_id) return reservation.executive_id;
    const lead = leads.find((l) => l.id === reservation.lead_id);
    return lead ? effectiveExecutiveOfLead(lead) : null;
  };
  /** Empresas visibles con los filtros en chips (`docs/03` §3.2). */
  const visibleCompanies = companies.filter((company) =>
    (!stageFilter || company.sale_state === stageFilter)
    && (!execFilter || (execFilter === 'sin' ? !company.owner_executive_id : String(company.owner_executive_id) === execFilter))
    && (!rubroFilter || String(company.rubro_id ?? '') === rubroFilter)
    && (!countryFilter || company.country === countryFilter)
    && (!originFilter || company.origin === originFilter)
    && (!contactFilter || company.contact_status === contactFilter)
    && (!noContactFilter || (noContactFilter === 'si' ? company.do_not_contact : !company.do_not_contact)),
  );
  const companyCursor = companyCursorStack.at(-1) ?? 0;
  const companyPageSize = 25;
  const pageCompanies = visibleCompanies
    .filter((company) => company.id > companyCursor)
    .slice(0, companyPageSize);
  const hasNextCompanyPage = pageCompanies.length > 0
    && visibleCompanies.some((company) => company.id > pageCompanies[pageCompanies.length - 1].id);
  const activeCompanyFilterCount = [stageFilter, execFilter, rubroFilter, countryFilter, originFilter, contactFilter, noContactFilter]
    .filter(Boolean).length;
  /** Paquetes en orden (`docs/03` §3.4: «Reordenar»). */
  const orderedPackages = [...packages].sort((a, b) => a.sort_order - b.sort_order);
  /** Países presentes en la cartera (filtro de Empresas y de Reportes). */
  const companyCountries = [...new Set(companies.map((company) => company.country))].sort();

  /** `docs/03` §3.1: «Exportar resumen» (CSV) del Inicio. */
  const exportSummary = () => {
    if (!summary) return;
    const quote = (value: unknown) => `"${String(value ?? '').replaceAll('"', '""')}"`;
    const rows: (string | number | null | undefined)[][] = [
      ['Resumen EMC', formatDateTime(new Date().toISOString())],
      ['Desde', dashSince || '—', 'Hasta', dashUntil || '—'],
      [],
      ['Ocupación por estado'], ['Estado', 'Stands'],
      ...Object.entries(summary.occupancy.by_status).map(([status, count]) => [status, count]),
      ['Ocupación por zona'], ['Zona', 'Disponibles', 'Reservados', 'Vendidos', 'Total'],
      ...Object.entries(summary.occupancy.by_zone).map(([zone, slot]) => [zone, slot.disponible, slot.reservado, slot.vendido, slot.total]),
      ['Ocupación por tipo'], ['Tipo', 'Disponibles', 'Reservados', 'Vendidos', 'Total'],
      ...Object.entries(summary.occupancy.by_type).map(([type, slot]) => [type, slot.disponible, slot.reservado, slot.vendido, slot.total]),
      [],
      ['Ventas', summary.sales.sales, summary.sales.amount, summary.sales.advance],
      ['Embudo'], ['Etapa', 'Oportunidades'],
      ...Object.entries(summary.funnel).map(([stage, count]) => [stage, count]),
      ['Carga por ejecutivo'], ['Ejecutivo', 'Abiertas', 'Ventas'],
      ...summary.load_by_executive.map((row) => [row.full_name, row.open_leads, row.sales]),
      ['Duplicados pendientes', summary.duplicates_pending],
      ['Sin actividad', summary.inactive.count, `> ${summary.inactive.days} días`],
      ...summary.inactive.items.map((item) => [item.lead_code, item.company, item.last_activity_at]),
    ];
    const csv = rows.map((row) => row.map(quote).join(',')).join('\r\n');
    downloadBlob('resumen-inicio-emc.csv', `\uFEFF${csv}`);
  };
  const exportCompanies = () => {
    const rows = [['empresa', 'pais', 'ciudad', 'estado_venta', 'informativo', 'actividades', 'origen', 'no_contactar'], ...companies.map((company) => [company.legal_name, company.country, company.city ?? '', company.sale_state_label, company.informative.join(' | '), String(company.seguimiento?.activities_count ?? 0), company.origin ?? '', company.do_not_contact ? 'sí' : 'no'])];
    downloadBlob('empresas-emc.csv', toCsv(rows), 'text/csv');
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
        <GlobalSearch user={user} onSelect={openSearchResult} />
        <div className="panel-user-menu"><NotificationsBell user={user} onOpenNotification={openAlert} /><span title={user.full_name}>{user.full_name}</span><button type="button" onClick={logout}>Salir</button></div>
      </header>
      <div className="panel-content">
        <nav id="panel-navigation" className={`panel-nav${menuOpen ? ' is-open' : ''}`} aria-label="Navegación del panel">
          {(['inicio', 'empresas', ...(user.role === 'admin' ? ['duplicados' as const] : []), 'stands', ...(user.role === 'admin' ? ['paquetes' as const, 'ejecutivos' as const, 'plantillas' as const] : []), 'oportunidades', 'reservas', 'documentos', 'reportes', 'agentes-ia', ...(user.role === 'admin' ? ['envios' as const, 'chat' as const, 'configuracion' as const, 'auditoria' as const] : []), 'perfil'] as PanelTab[]).map((item) => (
            <button key={item} className={tab === item ? 'active' : ''} aria-current={tab === item ? 'page' : undefined} onClick={() => { setTab(item); setMenuOpen(false); setError(''); setNotice(''); }}>
              {item === 'reportes' && user.role !== 'admin' ? 'Mis reportes' : PANEL_TEXT.tabs[item]}
            </button>
          ))}
        </nav>
        {tab === 'empresas' && <section>
          <h1>Empresas</h1>
          {error && <p role="alert">{error}</p>}
          {notice && <p role="status">{notice}</p>}
          <div className="panel-toolbar">
            <button className="btn btn-primary" onClick={() => { setError(''); setCreatingCompany(true); }}>Agregar empresa</button>
            <button className="btn btn-secondary" onClick={() => setImportOpen(true)}>Importar</button>
            {user.role === 'admin' && <button className="btn btn-secondary" onClick={() => setTab('duplicados')}>Revisar duplicados</button>}
            {user.role === 'admin' && <button className="btn btn-secondary" onClick={() => setReviewingImports(true)}>Importaciones pendientes</button>}
            <button className="btn btn-secondary" onClick={exportCompanies}>Exportar CSV</button>
            <button
              className="btn btn-secondary"
              disabled={busy || selectedCompanies.length === 0}
              onClick={() => inviteCompanies(selectedCompanies)}
            >
              Invitar seleccionadas ({selectedCompanies.length})
            </button>
            <button
              className="btn btn-secondary"
              disabled={busy || selectedCompanies.length === 0}
              onClick={() => { setError(''); setBulkNoContactOpen(true); }}
            >
              Marcar No contactar ({selectedCompanies.length})
            </button>
            {user.role === 'admin' && <>
              <label>Reasignar a<select value={reassignTarget} onChange={(event) => setReassignTarget(event.target.value)}><option value="">Elegir ejecutivo</option>{executives.filter((row) => row.status === 'activo').map((row) => <option key={row.id} value={row.id}>{row.profile?.display_name ?? row.full_name}</option>)}</select></label>
              <button className="btn btn-secondary" disabled={busy || !selectedCompanies.length || !reassignTarget} onClick={() => void bulkReassignCompanies()}>Reasignar seleccionadas</button>
            </>}
            <label>Vista<select value={companyView} onChange={(event) => setCompanyView(event.target.value as 'lista' | 'tablero')}><option value="lista">Lista</option><option value="tablero">Tablero por etapa</option></select></label>
          </div>
          {/* Filtros colapsables en chips (`docs/03` §0 y §3.2). */}
          <details className="panel-filters">
          <summary>{PANEL_TEXT.filterSummary} ({activeCompanyFilterCount})</summary>
          <div className="panel-chips">
            <label>Estado de venta<select value={stageFilter} onChange={(event) => setStageFilter(event.target.value)}><option value="">Todos los estados</option>{Object.entries(SALE_STATE_LABELS).map(([value, label]) => <option key={value} value={value}>{label}</option>)}</select></label>
            <label>Ejecutivo<select value={execFilter} onChange={(event) => setExecFilter(event.target.value)}><option value="">Todos</option><option value="sin">Sin ejecutivo</option>{executives.map((row) => <option key={row.id} value={row.id}>{row.profile?.display_name ?? row.full_name}</option>)}</select></label>
            <label>Rubro<select value={rubroFilter} onChange={(event) => setRubroFilter(event.target.value)}><option value="">Todos</option>{rubros.map((row) => <option key={row.id} value={row.id}>{row.name}</option>)}</select></label>
            <label>País<select value={countryFilter} onChange={(event) => setCountryFilter(event.target.value)}><option value="">Todos</option>{companyCountries.map((name) => <option key={name} value={name}>{name}</option>)}</select></label>
            <label>Origen<select value={originFilter} onChange={(event) => setOriginFilter(event.target.value)}><option value="">Todos</option>{['carga_ejecutivo', 'carga_admin', 'web', 'chat', 'whatsapp'].map((origin) => <option key={origin} value={origin}>{origin.replaceAll('_', ' ')}</option>)}</select></label>
            <label>Contacto<select value={contactFilter} onChange={(event) => setContactFilter(event.target.value)}><option value="">Todos</option><option value="con_contacto">Con contacto</option><option value="sin_contacto">Sin contacto</option></select></label>
            <label>No contactar<select value={noContactFilter} onChange={(event) => setNoContactFilter(event.target.value)}><option value="">Todos</option><option value="si">Solo «No contactar»</option><option value="no">Excluir «No contactar»</option></select></label>
            <button type="button" className="btn btn-link" onClick={() => { setStageFilter(''); setExecFilter(''); setRubroFilter(''); setCountryFilter(''); setOriginFilter(''); setContactFilter(''); setNoContactFilter(''); }}>{PANEL_TEXT.clearFilters}</button>
          </div>
          </details>
          {companyView === 'tablero' ? (
            <div className="panel-board">
              {Object.entries(SALE_STATE_LABELS).map(([saleState, label]) => {
                const items = visibleCompanies.filter((company) => company.sale_state === saleState);
                return <section key={saleState} className="panel-board-col">
                  <h2>{label} <span>({items.length})</span></h2>
                  {items.map((company) => (
                    <button key={company.id} onClick={() => openCompany(company)}>
                      <strong>{company.legal_name}</strong>
                      <small>{executiveNameOf(company)} · {company.country}</small>
                    </button>
                  ))}
                  {items.length === 0 && <p className="panel-hint">Sin empresas.</p>}
                </section>;
              })}
            </div>
          ) : (
            <>
            <p className="panel-pagination-summary">{pageCompanies.length} de {visibleCompanies.length} empresas · {PANEL_TEXT.pageOf} {companyCursorStack.length}</p>
            <div className="panel-list">{pageCompanies.map((company) => (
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
                <button type="button" className="panel-list-row-main" onClick={() => openCompany(company)}>
                  <strong>{company.legal_name}</strong>
                  <span>
                    {rubros.find((item) => item.id === company.rubro_id)?.name ?? 'Sin rubro'} · {executiveNameOf(company)} ·{' '}
                    {company.country}{company.city ? ` · ${company.city}` : ''}
                  </span>
                  <small>
                    <span className={saleStateClass(company.sale_state)}>{company.sale_state_label}</span>
                    {INFORMATIVE_ORDER.filter((k) => company.informative.includes(k)).map((k) => (
                      <span key={k} className="pill pill-green" style={{ marginLeft: 4 }}>{INFORMATIVE_LABELS[k] ?? k}</span>
                    ))}
                    {' '}· {company.seguimiento?.activities_count ?? 0} actividad(es) · Última: {lastActivityOf(company.id)} ·{' '}
                    {company.contact_status === 'con_contacto' ? 'Contacto ✓' : 'Sin contacto —'}{company.do_not_contact ? ' · No contactar' : ''}
                  </small>
                </button>
                <div className="panel-row-actions">
                  <button type="button" className="btn btn-secondary" onClick={() => openCompany(company)}>Ver detalle</button>
                  {!company.do_not_contact && (
                    <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => inviteCompanies([company.id])}>Invitar</button>
                  )}
                </div>
              </div>
            ))}{visibleCompanies.length === 0 && <p>No hay empresas con los filtros elegidos.</p>}</div>
            <nav className="panel-pagination" aria-label="Paginación de empresas">
              <button type="button" className="btn btn-secondary" disabled={companyCursorStack.length <= 1} onClick={() => setCompanyCursorStack((stack) => stack.length > 1 ? stack.slice(0, -1) : stack)}>{PANEL_TEXT.pagePrevious}</button>
              <span>{PANEL_TEXT.pageOf} {companyCursorStack.length}</span>
              <button type="button" className="btn btn-secondary" disabled={!hasNextCompanyPage} onClick={() => { const lastId = pageCompanies.at(-1)?.id; if (lastId !== undefined) setCompanyCursorStack((stack) => [...stack, lastId]); }}>{PANEL_TEXT.pageNext}</button>
            </nav>
            </>
          )}
        </section>}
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
        {tab === 'agentes-ia' && <SalesAgentsPanel companies={companies} rubros={rubros} role={user.role} />}
        {tab === 'plantillas' && user.role === 'admin' && <TemplatesPanel />}
        {tab === 'envios' && user.role === 'admin' && <OutboundPanel onOpenCompany={openCompanyById} />}
        {tab === 'reportes' && (user.role === 'admin'
          ? (
            <ReportsPanel
              mode="admin"
              executives={executives}
              rubros={rubros}
              executiveId={reportExecutiveId}
              onExecutiveIdChange={setReportExecutiveId}
            />
          )
          : <ReportsPanel mode="ejecutivo" />)}
        {tab === 'chat' && user.role === 'admin' && <ChatFaqPanel />}
        {tab === 'inicio' && <section>
          <h1>Hola, {user.full_name}</h1>
          <div className="panel-kpis">
            {user.role === 'admin' ? <>
              <article><span>Ocupación</span><strong>{stands.length ? `${occupied}/${stands.length}` : '—'}</strong></article>
              <article><span>Disponibles</span><strong>{available}</strong></article>
              <article><span>Reservados</span><strong>{reserved}</strong></article>
              <article><span>Vendidos</span><strong>{sold}</strong></article>
              <article><span>Ventas</span><strong>{formatReservationTotals('total_amount')}</strong></article>
              <article><span>Anticipos</span><strong>{formatReservationTotals('advance_amount')}</strong></article>
              <article><span>Leads sin contactar</span><strong>{newLeads.length}</strong></article>
              <article><span>Avance de meta</span><strong>{summary?.occupancy?.goal ? `${summary.occupancy.occupied}/${summary.occupancy.goal}` : 'Sin meta'}</strong></article>
            </> : <>
              <article><span>Oportunidades activas</span><strong>{activeLeads.length}</strong></article>
              <article><span>Nuevas sin contactar</span><strong>{newLeads.length}</strong></article>
              <article><span>Propuestas enviadas</span><strong>{proposalLeads.length}</strong></article>
              <article><span>Reservas</span><strong>{activeReservations.length}</strong></article>
              <article><span>Ventas</span><strong>{soldReservations.length}</strong></article>
              <article><span>Monto vendido</span><strong>{formatReservationTotals('total_amount')}</strong></article>
              <article><span>Avance de meta</span><strong>{homeSummary?.sales_goal ? `${homeSummary.cards.sales}/${homeSummary.sales_goal} ventas` : 'Sin meta'}</strong></article>
            </>}
          </div>
          <p>Inventario actualizado desde el sistema comercial. Bloqueos activos: {held}.</p>
          {/* `docs/03` §4.1: «Hoy» (próximas acciones y vencidas) y alertas de inactividad. */}
          {user.role === 'ejecutivo' && homeSummary && <>
            <h2>Hoy</h2>
            <div className="panel-list">
              {homeSummary.today.map((item) => (
                <button key={item.lead_id} onClick={() => { const lead = leads.find((row) => row.id === item.lead_id); if (lead) setSelected(lead); }}>
                  <strong>{item.lead_code}</strong>
                  <span>{item.company} · {item.next_action_at ? formatDateTime(item.next_action_at) : '—'}{item.overdue ? ' · vencida' : ''}</span>
                </button>
              ))}
              {homeSummary.today.length === 0 && <p>Sin acciones programadas para hoy.</p>}
            </div>
            <h2>Sin actividad ({homeSummary.inactive.count})</h2>
            <div className="panel-list">
              {homeSummary.inactive.items.map((item) => (
                <button key={item.lead_id} onClick={() => { const lead = leads.find((row) => row.id === item.lead_id); if (lead) setSelected(lead); }}>
                  <strong>{item.lead_code}</strong>
                  <span>{item.company} · última actividad {item.last_activity_at ? formatDate(item.last_activity_at) : '—'} (más de {homeSummary.inactive.days} días)</span>
                </button>
              ))}
              {homeSummary.inactive.count === 0 && <p>Sin oportunidades inactivas.</p>}
            </div>
          </>}
          <h2>Alertas y acciones pendientes ({newLeads.length + dueLeads.length + expiringStands.length})</h2>
          <div className="panel-list">
            {newLeads.map((lead) => <button key={`new-${lead.id}`} onClick={() => setSelected(lead)}><strong>Lead sin primer contacto</strong><span>{lead.code}</span></button>)}
            {dueLeads.map((lead) => <button key={`due-${lead.id}`} onClick={() => setSelected(lead)}><strong>Acción de seguimiento vencida</strong><span>{lead.code}</span></button>)}
            {expiringStands.map((stand) => <button key={`hold-${stand.id}`} onClick={() => { setTab('stands'); setSelected(stand); }}><strong>Stand por expirar</strong><span>{stand.code} · {stand.hold_expires_at ? new Date(stand.hold_expires_at).toLocaleTimeString('es-BO') : ''}</span></button>)}
            {newLeads.length === 0 && dueLeads.length === 0 && expiringStands.length === 0 && <p>No hay alertas comerciales activas.</p>}
          </div>
          {(summary || homeSummary) && <><h2>Alertas del sistema ({(user.role === 'admin' ? summary : homeSummary)?.alerts?.count ?? 0})</h2><div className="panel-list">
            {((user.role === 'admin' ? summary : homeSummary)?.alerts?.items ?? []).slice(0, 8).map((item) => (
              <button key={item.id} onClick={() => openAlert(item)}>
                <strong>{notificationLabel(item.kind)}</strong>
                <span>{item.sent_at ? formatDateTime(item.sent_at) : ''}</span>
              </button>
            ))}
            {((user.role === 'admin' ? summary : homeSummary)?.alerts?.items ?? []).length === 0 && <p>Sin alertas del sistema.</p>}
          </div></>}
          {user.role === 'admin' && <><h2>Embudo</h2><div className="panel-list">{SEGUIMIENTO_ORDER.slice(2).map((stage) => <article key={stage}><strong>{SEGUIMIENTO_LABELS[stage] ?? stage}</strong><span>{leads.filter((lead) => lead.stage === stage).length}</span></article>)}</div>
          {/* `docs/03` §3.1: filtro de fechas, exportar resumen, zona/tipo, carga y alertas con contador. */}
          <div className="panel-toolbar">
            <label>Desde<input type="date" value={dashSince} onChange={(event) => setDashSince(event.target.value)} /></label>
            <label>Hasta<input type="date" value={dashUntil} onChange={(event) => setDashUntil(event.target.value)} /></label>
            <button className="btn btn-secondary" onClick={() => void loadDashboard()}>Aplicar filtro</button>
            <button className="btn btn-secondary" disabled={!summary} onClick={exportSummary}>Exportar resumen</button>
          </div>
          {summary && <>
            <h2>Ocupación por zona</h2>
            <div className="panel-list">
              {Object.entries(summary.occupancy.by_zone).map(([zone, slot]) => <article key={zone}><strong>{zone}</strong><span>{slot.disponible} disp. · {slot.reservado} res. · {slot.vendido} vend. · {slot.total} total</span></article>)}
            </div>
            <h2>Ocupación por tipo</h2>
            <div className="panel-list">
              {Object.entries(summary.occupancy.by_type).map(([type, slot]) => <article key={type}><strong>{type}</strong><span>{slot.disponible} disp. · {slot.reservado} res. · {slot.vendido} vend. · {slot.total} total</span></article>)}
            </div>
            <h2>Carga por ejecutivo</h2>
            <div className="panel-list">
              {summary.load_by_executive.map((row) => <article key={row.user_id}><strong>{row.full_name}</strong><span>{row.open_leads} oportunidades abiertas · {row.sales} ventas</span></article>)}
              {summary.load_by_executive.length === 0 && <p>Sin ejecutivos registrados.</p>}
            </div>
            <h2>Duplicados pendientes ({summary.duplicates_pending})</h2>
            <div className="panel-list">
              <button onClick={() => setTab('duplicados')}><strong>Revisar cola de duplicados</strong><span>{summary.duplicates_pending} pares pendientes</span></button>
              {summary.duplicates_pending === 0 && <p>Sin duplicados pendientes.</p>}
            </div>
            <h2>Sin actividad ({summary.inactive.count})</h2>
            <div className="panel-list">
              {summary.inactive.items.map((item) => <button key={item.lead_id} onClick={() => { const lead = leads.find((row) => row.id === item.lead_id); if (lead) setSelected(lead); }}><strong>{item.lead_code}</strong><span>{item.company} · última actividad {item.last_activity_at ? formatDate(item.last_activity_at) : '—'} (más de {summary.inactive.days} días)</span></button>)}
              {summary.inactive.count === 0 && <p>Sin oportunidades inactivas.</p>}
            </div>
          </>}
          </>}
        </section>}
        {tab === 'perfil' && user.role === 'ejecutivo' && <section>
          <h1>Mi perfil</h1>{error && <p role="alert">{error}</p>}{notice && <p role="status">{notice}</p>}
          <form className="panel-edit-form" onSubmit={saveSelfProfile}>
            <label>Nombre visible<input name="display_name" defaultValue={selfProfile?.profile?.display_name ?? user.full_name} required maxLength={120} /></label>
            <label>Cargo<input name="job_title" defaultValue={selfProfile?.profile?.job_title ?? ''} maxLength={120} /></label>
            <label>Experiencia<textarea name="experience" defaultValue={selfProfile?.profile?.experience ?? ''} /></label>
            <label>Correo público<input name="public_email" type="email" defaultValue={selfProfile?.profile?.public_email ?? ''} /></label>
            <label>Foto de perfil (PNG o JPG, máx. 10 MB)<input name="avatar_file" type="file" accept=".png,.jpg,.jpeg,.webp" /></label>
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
              <strong>{stand.code}</strong><span>{stand.enabled ? (STAND_STATUS_LABELS[stand.status] ?? stand.status) : 'Inhabilitado'}</span>
            </button>
          ))}</div>
        </section>}
        {tab === 'paquetes' && user.role === 'admin' && <section>
          <h1>Paquetes comerciales</h1>
          {error && <p role="alert">{error}</p>}
          {notice && <p role="status">{notice}</p>}
          <div className="panel-toolbar"><button className="btn btn-primary" onClick={() => { setError(''); setCreatingPackage(true); }}>Crear paquete</button></div>
          <p className="panel-hint">Arrastra los paquetes o usa las flechas para «Reordenar» (§3.4).</p>
          <div className="panel-list">{orderedPackages.map((item, index) => (
            <div
              key={item.id}
              className={`panel-list-row panel-drag-row${dragPackageId === item.id ? ' is-dragging' : ''}`}
              draggable
              onDragStart={() => setDragPackageId(item.id)}
              onDragOver={(event) => event.preventDefault()}
              onDrop={() => { if (dragPackageId !== null) { void movePackage(dragPackageId, index); setDragPackageId(null); } }}
              onDragEnd={() => setDragPackageId(null)}
            >
              <button onClick={() => { setError(''); setSelected(item); }}>
                <strong>{item.name}</strong><span>{formatMoney(item.price, item.currency)}</span>
                <small>{item.active ? 'Activo' : 'Archivado'} · {item.applies_to}{item.description ? ` · ${item.description}` : ''}</small>
              </button>
              <div className="panel-row-actions">
                <button type="button" className="btn btn-secondary" disabled={busy || index === 0} onClick={() => void movePackage(item.id, index - 1)} aria-label={`Subir ${item.name}`}>↑</button>
                <button type="button" className="btn btn-secondary" disabled={busy || index === orderedPackages.length - 1} onClick={() => void movePackage(item.id, index + 1)} aria-label={`Bajar ${item.name}`}>↓</button>
              </div>
            </div>
          ))}{orderedPackages.length === 0 && <p>No hay paquetes cargados.</p>}</div>
        </section>}
        {tab === 'oportunidades' && <section>
          <h1>Oportunidades</h1>
          <div className="panel-list">{leads.map((lead) => (
            <button key={lead.id} onClick={() => setSelected(lead)}>
              <strong>{lead.code} · {companyNameOf(lead.company_id)}</strong>
              <span>{SEGUIMIENTO_LABELS[lead.stage] ?? lead.stage} · {executiveLabel(effectiveExecutiveOfLead(lead))}</span>
              <small>{lead.message ?? 'Solicitud comercial'}</small>
            </button>
          ))}{leads.length === 0 && <p>No hay oportunidades asignadas.</p>}</div>
        </section>}
        {tab === 'reservas' && <section>
          <h1>Reservas y ventas</h1>
          {error && <p role="alert">{error}</p>}
          {notice && <p role="status">{notice}</p>}
          {user.role === 'admin' && <div className="panel-toolbar"><button className="btn btn-primary" onClick={() => { setError(''); setCreatingDirectSale(true); }}>Registrar venta directa</button><button className="btn btn-secondary" onClick={() => {
            const rows = [
              ['stand', 'oportunidad', 'empresa', 'paquete', 'estado', 'monto', 'anticipo', 'moneda', 'ejecutivo'],
              ...reservations.map((row) => {
                const lead = leads.find((item) => item.id === row.lead_id);
                return [
                  stands.find((item) => item.id === row.stand_id)?.code ?? `#${row.stand_id}`,
                  lead?.code ?? `#${row.lead_id}`,
                  companyNameOf(lead?.company_id),
                  packages.find((item) => item.id === row.package_id)?.name ?? 'Beneficios básicos',
                  row.status,
                  row.total_amount ?? '',
                  row.advance_amount ?? '',
                  row.currency ?? '$us',
                  executiveLabel(effectiveExecutiveOfReservation(row)),
                ];
              }),
            ];
            downloadBlob('reservas-ventas.csv', toCsv(rows), 'text/csv');
          }}>Exportar CSV</button></div>}
          <div className="panel-list">{reservations.map((reservation) => {
            const stand = stands.find((row) => row.id === reservation.stand_id);
            const lead = leads.find((row) => row.id === reservation.lead_id);
            return <button key={reservation.id} onClick={() => { setError(''); setSelected(reservation); }}>
              <strong>{stand?.code ?? `Stand #${reservation.stand_id}`} · {lead?.code ?? `#${reservation.lead_id}`}</strong>
              <span>{companyNameOf(lead?.company_id)} · {executiveLabel(effectiveExecutiveOfReservation(reservation))}</span>
              <small>{reservationStatusLabel(reservation.status)} · {reservation.currency ?? '$us'} {reservation.total_amount ?? 'Pendiente de venta'}</small>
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
              <dt>Estado</dt><dd>{selected.enabled ? (selected.status === 'bloqueado_temporal'
                ? `Reservado (bloqueado ${countdownTo(selected.hold_expires_at, standClock).text})`
                : (STAND_STATUS_LABELS[selected.status] ?? selected.status)) : 'Inhabilitado'}</dd>
              <dt>Zona</dt><dd>{zones.find((zone) => zone.id === selected.zone_id)?.name ?? selected.zone_id}</dd>
              <dt>Ubicación</dt><dd>{selected.location_label ?? '—'}</dd>
              <dt>Tipo</dt><dd>{selected.type}</dd>
              <dt>Área</dt><dd>{selected.area_m2} m²</dd>
              <dt>Precio</dt><dd>{formatMoney(Number(selected.area_m2) * Number(selected.price_per_m2), selected.currency)} ({selected.currency} {selected.price_per_m2} / m²)</dd>
              <dt>Cuenta regresiva</dt><dd>{selected.status === 'bloqueado_temporal' && selected.hold_expires_at
                ? `Bloqueo hasta ${formatDateTime(selected.hold_expires_at)}`
                : '—'}</dd>
              {/* `docs/03` §4.3: los datos del cliente solo en stands propios (ejecutivo). */}
              {(() => {
                const reservation = reservations.find((row) => row.stand_id === selected.id && row.status !== 'cancelado');
                const visible = user.role === 'admin' || (reservation !== undefined && reservation.executive_id === user.id);
                if (!visible) return null;
                const lead = reservation ? leads.find((row) => row.id === reservation.lead_id) : null;
                return <>
                  <dt>Empresa</dt><dd>{lead ? companyNameOf(lead.company_id) : '—'}</dd>
                  <dt>Ejecutivo</dt><dd>{reservation ? executiveLabel(effectiveExecutiveOfReservation(reservation)) : '—'}</dd>
                </>;
              })()}
            </dl>
            <details className="panel-history">
              <summary>Historial</summary>
              <button type="button" className="btn btn-secondary" onClick={() => void loadStandEvents(selected.id)}>Cargar historial</button>
              <ul>{standEvents.map((item) => (
                <li key={item.id}>{formatDateTime(item.created_at)} · {item.from_status ?? '—'} → {item.to_status}{item.reason ? ` · ${item.reason}` : ''}</li>
              ))}</ul>
            </details>
            {/* `docs/03` §4.3 y `docs/05` §2.4: «Reservar para un cliente» (stand disponible y oportunidad propia). */}
            {user.role === 'ejecutivo' && selected.enabled && selected.status === 'disponible' && (
              <form className="panel-edit-form" onSubmit={(event) => void reserveForClient(event, selected.id)}>
                <h3>Reservar para un cliente</h3>
                <label>Oportunidad propia<select name="lead_id" required defaultValue="">{leads.filter((lead) => lead.executive_id === user.id && !['vendido', 'descartado'].includes(lead.stage)).map((lead) => <option key={lead.id} value={lead.id}>{lead.code} · {companyNameOf(lead.company_id)}</option>)}</select></label>
                <label>Paquete<select name="package_id"><option value="">Beneficios básicos</option>{packages.filter((item) => item.active).map((item) => <option key={item.id} value={item.id}>{item.name} · {item.currency} {item.price}</option>)}</select></label>
                <button className="btn btn-primary" disabled={busy || !leads.some((lead) => lead.executive_id === user.id && !['vendido', 'descartado'].includes(lead.stage))}>Reservar para un cliente</button>
              </form>
            )}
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
            {/* `docs/03` §3.4: «Archivar» en lugar de eliminar; con ventas solo se desactiva. */}
            {selected.active && <div className="panel-steps-actions">
              <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => void archivePackage(selected)}>Archivar paquete</button>
            </div>}
          </> : 'stage' in selected ? <>
            <span className="section-tag">Oportunidad</span><h2>{(selected as Lead).code}</h2>
            <dl><dt>Etapa</dt><dd>{SEGUIMIENTO_LABELS[(selected as Lead).stage] ?? (selected as Lead).stage}</dd><dt>Empresa</dt><dd>{companyNameOf((selected as Lead).company_id)}</dd><dt>Ejecutivo</dt><dd>{executiveLabel((selected as Lead).executive_id)}</dd><dt>Última actividad</dt><dd>{(selected as Lead).last_activity_at ? formatDateTime((selected as Lead).last_activity_at!) : '—'}</dd></dl>
            {error && <p role="alert">{error}</p>}
            <form className="panel-edit-form" onSubmit={changeLeadStage}>
              <h3>Seguimiento</h3>
              <label>Etapa<select name="stage" defaultValue={(selected as Lead).stage}>{LEAD_STAGE_OPTIONS.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}</select></label>
              <label>Motivo (obligatorio al descartar)<input name="reason" maxLength={200} /></label>
              <button className="btn btn-primary" disabled={busy}>Actualizar etapa</button>
            </form>
            <form className="panel-edit-form" onSubmit={saveActivity}>
              <h3>Registrar actividad</h3>
              <label>Tipo<select name="type">{ACTIVITY_TYPE_OPTIONS.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}</select></label>
              <label>Resumen<textarea name="summary" required minLength={1} /></label>
              <label>Próxima acción<input name="next_action_at" type="datetime-local" /></label>
              <button className="btn btn-secondary" disabled={busy}>Guardar actividad</button>
            </form>
            <h3>Línea de tiempo</h3>
            <div className="panel-list">
              {leadActivities.map((activity) => (
                <article key={activity.id}>
                  <strong>{ACTIVITY_TYPE_LABELS[activity.type] ?? activity.type}</strong>
                  <span>{formatDateTime(activity.occurred_at)}</span>
                  <small>{activity.summary}{activity.next_action_at ? ` · próxima acción ${formatDateTime(activity.next_action_at)}` : ''}</small>
                </article>
              ))}
              {leadActivities.length === 0 && <p>Sin actividades registradas.</p>}
            </div>
            {user.role === 'admin' && (
              <form className="panel-edit-form" onSubmit={reassignLead}>
                <h3>Reasignar oportunidad</h3>
                <label>Ejecutivo<select name="executive_id" required defaultValue=""><option value="">Elegir ejecutivo</option>{executives.filter((row) => row.status === 'activo').map((row) => <option key={row.id} value={row.id}>{row.profile?.display_name ?? row.full_name}</option>)}</select></label>
                <button className="btn btn-secondary" disabled={busy}>Reasignar</button>
              </form>
            )}
            <h3>Stands seleccionados</h3>
            <p className="panel-hint">Stands que esta oportunidad tiene asignados y su estado. Puedes cambiarlos o agregar más mientras esté en negociación.</p>
            {renderLeadStands(selected as Lead, true)}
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
              <button className="btn btn-secondary" type="button" disabled={busy} onClick={() => { setReportExecutiveId((selected as ExecutiveOut).id); setSelected(null); setTab('reportes'); }}>Ver desempeño</button>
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
          </> : 'legal_name' in selected ? (() => {
            // Ventana flotante de la empresa (`docs/03` §3.2 y §4.2): pestañas.
            const company = selected as Company;
            const companyLeads = leads.filter((lead) => lead.company_id === company.id);
            const companyReservations = reservations.filter((row) => companyLeads.some((lead) => lead.id === row.lead_id));
            const tabLabel = { resumen: 'Resumen', seguimiento: 'Seguimiento', stands: 'Stands', documentos: 'Documentos', envios: 'Envíos', historial: 'Historial' } as const;
            return <>
              <span className="section-tag">Empresa</span><h2>{company.legal_name}</h2>
              <dl>
                <dt>Estado de venta</dt><dd><span className={saleStateClass(company.sale_state)}>{company.sale_state_label}</span></dd>
                <dt>Informativo</dt><dd>{company.informative.length > 0 ? INFORMATIVE_ORDER.filter((k) => company.informative.includes(k)).map((k) => <span key={k} className="pill pill-green" style={{ marginRight: 4 }}>{INFORMATIVE_LABELS[k] ?? k}</span>) : 'Sin documentos aún'}</dd>
                <dt>Seguimiento</dt><dd>{company.seguimiento?.activities_count ?? 0} actividad(es){company.seguimiento?.last_activity_type ? ` · última: ${company.seguimiento.last_activity_type}` : ''}</dd>
                <dt>Origen</dt><dd>{company.origin ?? '—'}</dd>
                <dt>Ejecutivo</dt><dd>{executiveNameOf(company)}</dd>
              </dl>
              {error && <p role="alert">{error}</p>}
              <div className="panel-toolbar">
                {(Object.keys(tabLabel) as (keyof typeof tabLabel)[]).map((item) => (
                  <button key={item} type="button" className={companyTab === item ? 'btn btn-primary' : 'btn btn-secondary'} onClick={() => { setCompanyTab(item); void loadCompanyTab(company.id, item); }}>{tabLabel[item]}</button>
                ))}
              </div>
              {companyTab === 'resumen' && <>
                <div className="panel-edit-form">
                  <h3>Reserva actual</h3>
                  <p className="panel-hint">Stands seleccionados y estado. El detalle y las acciones están en la pestaña «Stands».</p>
                  {companyLeads.map((lead) => (
                    <div key={lead.id}>
                      {lead.items && lead.items.length > 0 ? lead.items.map((item) => (
                        <p key={item.id}>
                          <strong>Stand {item.stand_code ?? `#${item.stand_id}`}</strong>{' '}
                          <span className={standStatusClass(item.stand_status)}>{standDisplayStatus(item.stand_status, item.stand_hold_expires_at)}</span>
                          {item.package_name ? ` · ${item.package_name}` : ''}
                        </p>
                      )) : <p>Sin stands en la oportunidad {lead.code}.</p>}
                    </div>
                  ))}
                  {companyLeads.length === 0 && <p>Sin oportunidades todavía.</p>}
                </div>
                <div className="panel-steps-actions">
                  <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => inviteCompanies([company.id])}>Invitar</button>
                  <button type="button" className="btn btn-primary" onClick={() => { setWizardCompany(company.id); setTab('documentos'); setSelected(null); }}>Generar documento</button>
                </div>
                {!company.do_not_contact && <form className="panel-line-row" onSubmit={(event) => { event.preventDefault(); void markCompanyDoNotContact(company, String(new FormData(event.currentTarget).get('reason') ?? '')); }}>
                  <label>Motivo de «No contactar»<input name="reason" maxLength={200} /></label>
                  <button type="submit" className="btn btn-secondary" disabled={busy}>Marcar No contactar</button>
                </form>}
                <form className="panel-edit-form" onSubmit={saveCompany}>
                  <h3>Completar datos</h3>
                  <p className="panel-hint">Agrega los datos faltantes que el cliente no dio en el formulario.</p>
                  <label>Razón social<input name="legal_name" defaultValue={company.legal_name} required maxLength={200} /></label>
                  <label>País<input name="country" defaultValue={company.country} required maxLength={60} /></label>
                  <label>Departamento<input name="department" defaultValue={company.department ?? ''} maxLength={80} /></label>
                  <label>Ciudad<input name="city" defaultValue={company.city ?? ''} maxLength={80} /></label>
                  <label>Rubro<select name="rubro_id" defaultValue={company.rubro_id ?? ''}><option value="">Sin rubro</option>{rubros.filter((item) => item.active).map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select></label>
                  <label>NIT<input name="tax_id" defaultValue={company.tax_id ?? ''} maxLength={40} /></label>
                  <label>Sitio web<input name="website" type="url" defaultValue={company.website ?? ''} maxLength={200} /></label>
                  <button className="btn btn-primary" disabled={busy}>Guardar / Completar datos</button>
                </form>
              </>}
              {companyTab === 'seguimiento' && <>
                <h3>Contactos</h3>
                <div className="panel-list">
                  {companyContacts.map((contact) => (
                    <article key={contact.id}>
                      <strong>{contact.full_name ?? 'Contacto'}</strong>
                      <span>{contact.position ?? '—'}{contact.is_primary ? ' · Principal' : ''}</span>
                      <small>
                        {contact.whatsapp_e164 && <a href={`https://wa.me/${contact.whatsapp_e164.replace('+', '')}`} target="_blank" rel="noreferrer">WhatsApp</a>}
                        {contact.whatsapp_e164 && contact.phone ? ' · ' : ''}
                        {contact.phone && <a href={`tel:${contact.phone}`}>Llamar</a>}
                        {(contact.whatsapp_e164 || contact.phone) && contact.email ? ' · ' : ''}
                        {contact.email && <a href={`mailto:${contact.email}`}>Correo{contact.email_valid ? '' : ' (inválido)'}</a>}
                      </small>
                    </article>
                  ))}
                  {companyContacts.length === 0 && <p>Sin contactos registrados.</p>}
                </div>
                <h3>Oportunidades</h3>
                <div className="panel-list">
                  {companyLeads.map((lead) => (
                    <article key={lead.id}>
                      <strong>{lead.code}</strong>
                      <span>{lead.stage in SEGUIMIENTO_LABELS ? SEGUIMIENTO_LABELS[lead.stage] : lead.stage} · última actividad {lead.last_activity_at ? formatDate(lead.last_activity_at) : '—'}</span>
                      <div className="panel-steps-actions">
                        <button type="button" className="btn btn-secondary" onClick={() => setSelected(lead)}>Abrir seguimiento</button>
                        {!lead.first_contact_at && <button type="button" className="btn btn-secondary" disabled={busy} onClick={() => void markFirstContact(lead)}>Contacté por WhatsApp</button>}
                      </div>
                    </article>
                  ))}
                  {companyLeads.length === 0 && <p>Sin oportunidades.</p>}
                </div>
              </>}
              {companyTab === 'stands' && <>
                <h3>Stands de la reserva</h3>
                <p className="panel-hint">Estos son los stands que esta empresa seleccionó y su estado actual. Mientras la oportunidad esté en negociación puedes cambiar un stand por otro disponible o agregar uno nuevo.</p>
                {companyLeads.map((lead) => (
                  <section key={lead.id}>
                    <h4>Oportunidad {lead.code} · {SEGUIMIENTO_LABELS[lead.stage] ?? lead.stage}</h4>
                    {renderLeadStands(lead, true)}
                  </section>
                ))}
                {companyLeads.length === 0 && <p>Sin oportunidades todavía.</p>}
                {companyReservations.length > 0 && <p className="panel-hint">Reservas registradas: {companyReservations.length}.</p>}
              </>}
              {companyTab === 'documentos' && <>
                <p>Genera una constancia, propuesta, contrato o invitación con el asistente de cuatro pasos.</p>
                <div className="panel-steps-actions">
                  <button type="button" className="btn btn-primary" onClick={() => { setWizardCompany(company.id); setTab('documentos'); setSelected(null); }}>Generar documento</button>
                </div>
              </>}
              {companyTab === 'envios' && <>
                <h3>Correos enviados a esta empresa</h3>
                <p className="panel-hint">Historial de los mensajes que se le han enviado (invitación, constancia, seguimiento, etc.).</p>
                <div className="panel-list">
                  {companyOutbound.map((item) => (
                    <article key={item.id}>
                      <strong>{OUTBOUND_KIND_LABELS[item.kind] ?? item.kind}</strong>
                      <span>{OUTBOUND_STATUS_LABELS[item.status] ?? item.status}</span>
                      <small>{item.to_address} · {item.subject}{item.sent_at ? ` · ${formatDateTime(item.sent_at)}` : ''}</small>
                    </article>
                  ))}
                  {companyOutbound.length === 0 && <p>Sin envíos registrados.</p>}
                </div>
              </>}
              {companyTab === 'historial' && <>
                <h3>Historial (auditoría)</h3>
                <div className="panel-list">
                  {companyHistory.map((item) => (
                    <article key={item.id}>
                      <strong>{item.action}</strong>
                      <span>{item.entity} #{item.entity_id}</span>
                      <small>{item.created_at ? formatDateTime(item.created_at) : ''} · {item.actor_kind}</small>
                    </article>
                  ))}
                  {companyHistory.length === 0 && <p>Sin registros de auditoría.</p>}
                </div>
              </>}
            </>;
          })() : <>
            <span className="section-tag">Reserva</span>
            <h2>Stand {stands.find((stand) => stand.id === (selected as Reservation).stand_id)?.code ?? `Stand #${(selected as Reservation).stand_id}`}</h2>
            <dl><dt>Estado</dt><dd>{reservationStatusLabel((selected as Reservation).status)}</dd><dt>Oportunidad</dt><dd>{leads.find((lead) => lead.id === (selected as Reservation).lead_id)?.code ?? `#${(selected as Reservation).lead_id}`}</dd><dt>Empresa</dt><dd>{companyNameOf(leads.find((lead) => lead.id === (selected as Reservation).lead_id)?.company_id)}</dd><dt>Ejecutivo</dt><dd>{executiveLabel((selected as Reservation).executive_id)}</dd><dt>Monto</dt><dd>{(selected as Reservation).currency ?? '$us'} {(selected as Reservation).total_amount ?? 'Por confirmar'}</dd></dl>
            {error && <p role="alert">{error}</p>}
            {/* `docs/03` §6.1: estado, inicio de negociación, vencimiento y tiempo restante. */}
            {((selected as Reservation).status === 'bloqueo_temporal' || (selected as Reservation).status === 'en_negociacion') && (
              <p className="panel-hint">
                {(selected as Reservation).status === 'bloqueo_temporal'
                  ? `Bloqueo inicial hasta ${formatDateTime((selected as Reservation).initial_hold_expires_at)}`
                  : `Negociación iniciada ${formatDateTime((selected as Reservation).negotiation_started_at)} · vence ${formatDateTime((selected as Reservation).negotiation_expires_at)}`}
                {' · restante '}
                {holdRemainingText(
                  (selected as Reservation).status === 'bloqueo_temporal'
                    ? (selected as Reservation).initial_hold_expires_at
                    : (selected as Reservation).negotiation_expires_at,
                ) || 'vencido'}
              </p>
            )}
            {(selected as Reservation).status === 'bloqueo_temporal' && (
              <div className="panel-steps-actions">
                <button type="button" className="btn btn-primary" disabled={busy} onClick={() => void updateReservation(null, 'start')}>Iniciar negociación</button>
              </div>
            )}
            {(selected as Reservation).status === 'en_negociacion' && <>
              <div className="panel-steps-actions">
                <button type="button" className="btn btn-primary" disabled={busy} onClick={() => void updateReservation(null, 'confirm')}>Confirmar reserva</button>
              </div>
              {user.role === 'admin' && (
                <form className="panel-edit-form" onSubmit={(event) => updateReservation(event, 'extend')}>
                  <h3>Extender negociación</h3>
                  <p className="panel-hint">Solo administrador; el motivo, el vencimiento anterior y el nuevo quedan auditados (EMC-018).</p>
                  <label>Motivo<input name="reason" required maxLength={500} /></label>
                  <label>Nuevo vencimiento<input name="new_expires_at" type="datetime-local" required /></label>
                  <button className="btn btn-secondary" disabled={busy}>Extender plazo</button>
                </form>
              )}
            </>}
            {(selected as Reservation).status === 'reservado' && <>
              <form className="panel-edit-form" onSubmit={(event) => updateReservation(event, 'sell')}>
                <h3>Registrar venta</h3>
                <label>Monto total<input name="total_amount" type="number" min="0.01" step="0.01" defaultValue={(selected as Reservation).total_amount ?? ''} required /></label>
                <label>Anticipo<input name="advance_amount" type="number" min="0" step="0.01" /></label>
                <label>Moneda<input name="currency" defaultValue={(selected as Reservation).currency ?? '$us'} maxLength={8} /></label>
                <label>Comprobante (PDF o imagen, máx. 10 MB; obligatorio con anticipo)<input name="proof_file" type="file" accept=".pdf,image/*" /></label>
                <label>Contrato firmado (PDF; puede subirse después)<input name="contract_file" type="file" accept=".pdf" /></label>
                <label>Referencia del comprobante (solo si no adjunta archivo)<input name="proof_key" maxLength={255} /></label>
                <label>Motivo si ajusta el monto<input name="adjust_reason" maxLength={200} /></label>
                <label>Notas<textarea name="notes" /></label>
                <button className="btn btn-primary" disabled={busy}>Confirmar venta</button>
              </form>
            </>}
            {/* `docs/03` §3.5 y §6.1: «Liberar» aplica al bloqueo, la negociación y la reserva confirmada. */}
            {['bloqueo_temporal', 'en_negociacion', 'reservado'].includes((selected as Reservation).status) && (
              <form className="panel-edit-form" onSubmit={(event) => updateReservation(event, 'release')}>
                <h3>Liberar reserva</h3>
                <label>Motivo<input name="reason" required maxLength={200} /></label>
                <label>Etapa del lead<select name="stage" defaultValue="descartado">{LEAD_STAGE_RELEASE_OPTIONS.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}</select></label>
                <button className="btn btn-secondary" disabled={busy}>Liberar stand</button>
              </form>
            )}
            {/* `docs/03` §3.5 y `docs/05` §3.6: «Cancelar venta» es solo del administrador. */}
            {user.role === 'admin' && <form className="panel-edit-form" onSubmit={(event) => updateReservation(event, 'cancel')}>
              <h3>Cancelar {(selected as Reservation).status === 'vendido' ? 'venta' : 'reserva'}</h3>
              <label>Motivo<input name="reason" required maxLength={200} /></label>
              <label>Etapa del lead<select name="stage" defaultValue="descartado">{LEAD_STAGE_RELEASE_OPTIONS.map((option) => <option key={option.value} value={option.value}>{option.label}</option>)}</select></label>
              <button className="btn btn-secondary" disabled={busy}>Cancelar {(selected as Reservation).status === 'vendido' ? 'venta' : 'reserva'}</button>
            </form>}
          </>}
        </section>
      </div>}
      {reviewingImports && user.role === 'admin' && (
        <div className="panel-modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget) setReviewingImports(false); }}>
          <section className="panel-modal" role="dialog" aria-modal="true" aria-label="Importaciones pendientes de aprobación">
            <button className="panel-modal-close" onClick={() => setReviewingImports(false)} aria-label="Cerrar">×</button>
            <ImportApprovalPanel
              onDone={() => loadPanel(user)}
              onClose={() => setReviewingImports(false)}
              onOpenCompany={(companyId) => { setReviewingImports(false); setTab('empresas'); openCompanyById(companyId); }}
            />
          </section>
        </div>
      )}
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
                /> {stand.code} · {stand.area_m2} m² · {formatMoney(Number(stand.area_m2) * Number(stand.price_per_m2), stand.currency)}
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
            <label>Moneda<input name="currency" defaultValue="$us" maxLength={8} /></label>
            <label>Fecha de la venta<input name="sale_date" type="date" /></label>
            <label>Comprobante (PDF o imagen, máx. 10 MB)<input name="proof_file" type="file" accept=".pdf,image/*" /></label>
            <label>Contrato firmado (PDF)<input name="contract_file" type="file" accept=".pdf" /></label>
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
      {importOpen && <div className="panel-modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget && !busy) setImportOpen(false); }}>
        <section className="panel-modal panel-import-modal" role="dialog" aria-modal="true" aria-labelledby="import-companies-title">
          <button type="button" className="panel-modal-close" onClick={() => setImportOpen(false)} aria-label="Cerrar">×</button>
          <h2 id="import-companies-title">Importar empresas</h2>
          <ImportCompaniesPanel user={user} executives={executives} onDone={async () => { await loadPanel(user); setImportOpen(false); }} />
        </section>
      </div>}
      {bulkNoContactOpen && <div className="panel-modal-backdrop" onMouseDown={(event) => { if (event.target === event.currentTarget && !busy) setBulkNoContactOpen(false); }}>
        <section className="panel-modal" role="dialog" aria-modal="true" aria-labelledby="bulk-no-contact-title">
          <button className="panel-modal-close" onClick={() => setBulkNoContactOpen(false)} aria-label="Cerrar">×</button>
          <span className="section-tag">Empresas</span><h2 id="bulk-no-contact-title">Marcar «No contactar»</h2>
          <p>Se marcarán {selectedCompanies.length} empresas: entran a la lista de exclusión y se cancelan sus envíos pendientes (`docs/06` AF-09).</p>
          {error && <p role="alert">{error}</p>}
          <form className="panel-edit-form" onSubmit={(event) => {
            event.preventDefault();
            const reason = String(new FormData(event.currentTarget).get('reason') ?? '');
            void bulkDoNotContact(reason);
          }}>
            <label>Motivo<input name="reason" maxLength={200} /></label>
            <button className="btn btn-primary" disabled={busy}>{busy ? 'Marcando…' : 'Confirmar'}</button>
          </form>
        </section>
      </div>}
    </main>
  );
}
