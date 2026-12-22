/**
 * Tipos de las respuestas de la API. Se derivan de los esquemas Pydantic de
 * `backend/app/modules/<modulo>/schemas.py` (formas exactas de respuesta).
 */

// ---------------------------------------------------------------- Autenticación

export type UserRole = 'admin' | 'ejecutivo';

export interface UserOut {
  id: number;
  email: string;
  full_name: string;
  role: UserRole;
  status: string;
  last_login_at?: string | null;
}

export interface TokenResponse {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: UserOut;
}

export interface ExecutiveProfile {
  display_name: string | null;
  job_title: string | null;
  experience: string | null;
  whatsapp_e164: string | null;
  public_email: string | null;
  avatar_key: string | null;
  accepts_assignments: boolean | null;
  sales_goal: number | null;
}

export interface ExecutiveOut extends UserOut {
  profile: ExecutiveProfile | null;
  load?: number;
}

// ---------------------------------------------------------------- Público

export type PublicStatus = 'disponible' | 'reservado' | 'vendido';

/** `GET /v1/public/stands` (vista `public_stands_data`). */
export interface PublicStand {
  id: number;
  code: string;
  zone: string;
  location_label?: string | null;
  type: 'interior' | 'exterior';
  area_m2: string;
  price: string;
  currency: string;
  map_ref?: string | null;
  benefits: string[];
  status: PublicStatus;
}

/** `GET /v1/public/packages`. */
export interface PublicPackage {
  id: number;
  name: string;
  description: string | null;
  price: string;
  currency: string;
  benefits: string[];
  applies_to: 'interior' | 'exterior' | 'ambos';
}

export interface PublicEvent {
  name: string;
  event_date: string | null;
  venue: string;
  goals: Record<string, unknown>;
  /** Ajustes del panel que usa el sitio público (`docs/03` §1.1–1.2). */
  limits?: {
    /** `hold.max_stands`: máximo de stands por solicitud. */
    max_stands_per_request?: number;
  };
  /** `legal.texts.aviso_datos`: aviso de tratamiento de datos. */
  aviso_datos?: string;
}

/** Línea de stand de la solicitud (`POST /v1/public/requests`). */
export interface PublicRequestStandIn {
  stand_id: number;
  package_id: number | null;
}

export interface PublicRequestIn {
  empresa: string;
  correo: string;
  rubro: string;
  pais: string;
  whatsapp: string;
  stands?: PublicRequestStandIn[];
  /**
   * Origen del lead (`docs/04` §1.3, AF-01): el sitio envía `web`, el botón
   * flotante de WhatsApp `whatsapp` y el chat `chat`.
   */
  origin?: 'web' | 'whatsapp' | 'chat';
  /** Conversación del chat que originó la solicitud (AF-06, `docs/06` §2). */
  conversation_id?: number;
  /** Honeypot: debe ir vacío. */
  web?: string;
  /** Token de Turnstile (solo si hay clave configurada). */
  turnstile_token?: string;
}

export interface PublicExecutive {
  full_name: string;
  job_title: string | null;
  whatsapp_e164: string | null;
  public_email: string | null;
}

export interface PublicRequestStandOut {
  stand_id?: number;
  code?: string;
  package_id?: number | null;
  package_name?: string | null;
  [key: string]: unknown;
}

// ----------------------------------------------------------------- Chat público

/** Acciones de interfaz que devuelve el chat (`docs/06` AF-06, `docs/03` §1.4). */
export type ChatAction =
  | 'abrir_formulario'
  | 'hablar_ejecutivo'
  | 'ver_plano'
  | 'ver_paquetes'
  | 'ninguna';

/** `POST /v1/public/chat` (`ChatOut` en `docs/04` §6.1). */
export interface ChatReplyOut {
  respuesta: string;
  intencion: string;
  accion_ui: ChatAction;
  conversation_id: number;
  derivada: boolean;
  sugerencias?: string[];
}

/** `POST /v1/public/requests` (201). */
export interface PublicRequestOut {
  code: string;
  expires_at: string | null;
  executive: PublicExecutive;
  constancia_url?: string | null;
  whatsapp_url?: string | null;
  stands?: PublicRequestStandOut[];
}

// ------------------------------------------------- Chat y FAQ (panel admin)

/** Límites operativos del chat (`docs/03` §1.4 y `docs/06` AF-06). */
export interface ChatLimites {
  max_caracteres: number;
  mensajes_por_ip: number;
  ventana_minutos: number;
}

/** `GET/PUT /v1/admin/chat/config` (`docs/04` §1.1: `chat.config`).
 *
 * El chat es solo preguntas frecuentes (`docs/04` §7): sin prompt de modelo,
 * sin reglas de asistente y sin proveedores. */
export interface ChatConfig {
  limites: ChatLimites;
  mensaje_sin_ia: string;
}

/** Pregunta frecuente (`docs/03` §3.10). */
export interface FaqItemOut {
  id: number;
  question: string;
  answer: string;
  keywords: string[];
  language: string;
  active: boolean;
}

/** Resultado del botón «Probar» (`docs/03` §3.10). */
export interface FaqTestResult {
  matched: boolean;
  item?: { id: number; question: string; answer: string; rank: number } | null;
}

/** Mensaje de la transcripción (`docs/03` §3.10). */
export interface ChatMessageOut {
  id: number;
  role: 'usuario' | 'asistente' | 'sistema';
  content: string;
  created_at: string | null;
}

/** Conversación del chat público (`docs/03` §3.10). */
export interface ConversationOut {
  id: number;
  created_at: string | null;
  intent: string | null;
  status: 'abierta' | 'derivada' | 'cerrada';
  lead_id: number | null;
  lead_code: string | null;
  mensajes: number;
  ultimo: string;
  messages?: ChatMessageOut[];
}

/** «Convertir en lead» (`docs/03` §3.10): los cinco campos del formulario público. */
export interface ToLeadIn {
  empresa: string;
  correo: string;
  rubro: string;
  pais: 'Bolivia' | 'Perú' | 'Brasil' | 'Argentina' | 'Otro';
  whatsapp: string;
}

// ---------------------------------------------------------------- Inventario

export type StandStatus = 'disponible' | 'bloqueado_temporal' | 'reservado' | 'vendido';

export interface Zone {
  id: number;
  name: string;
}

export interface Stand {
  id: number;
  code: string;
  zone_id: number;
  type: 'interior' | 'exterior';
  area_m2: string;
  price_per_m2: string;
  currency: string;
  status: StandStatus;
  public_status: PublicStatus | StandStatus;
  enabled: boolean;
  hold_expires_at: string | null;
  held_by_lead_id: number | null;
  map_ref: string | null;
  location_label: string | null;
  notes: string | null;
  updated_at: string;
}

export interface StandEvent {
  id: number;
  stand_id: number;
  from_status: string | null;
  to_status: string;
  actor_kind: string | null;
  actor_id: number | null;
  lead_id: number | null;
  reason: string | null;
  created_at: string;
}

export interface Package {
  id: number;
  name: string;
  description: string | null;
  price: string;
  currency: string;
  benefits: string[];
  applies_to: 'interior' | 'exterior' | 'ambos';
  active: boolean;
  sort_order: number;
}

// ---------------------------------------------------------------- CRM

/** Dimensión **Venta**: proceso comercial de la empresa (no se mezcla con las
 *  otras dimensiones). */
export type SaleState =
  | 'en_prospeccion'
  | 'reservado'
  | 'en_negociacion'
  | 'vendido'
  | 'descartado';

/** Dimensión **Seguimiento**: resumen de la línea de tiempo de actividades. */
export interface CompanySeguimiento {
  activities_count: number;
  last_activity_type: string | null;
  last_activity_at: string | null;
}

export type Seguimiento =
  | 'sin_seguimiento'
  | 'invitada'
  | 'nuevo'
  | 'contactado'
  | 'interesado'
  | 'propuesta_enviada'
  | 'negociacion'
  | 'reservado'
  | 'vendido'
  | 'descartado';

export interface Company {
  id: number;
  legal_name: string;
  normalized_name: string;
  rubro_id: number | null;
  country: string;
  department: string | null;
  city: string | null;
  tax_id: string | null;
  website: string | null;
  social: Record<string, string> | null;
  origin: string | null;
  owner_executive_id: number | null;
  contact_status: string | null;
  do_not_contact: boolean;
  status: string;
  invited_at: string | null;
  created_by: number | null;
  // Tres dimensiones separadas (no unificadas).
  sale_state: SaleState;
  sale_state_label: string;
  /** Informativo: tipos de documento alcanzados (badges). */
  informative: string[];
  /** Seguimiento: resumen de actividades. */
  seguimiento: CompanySeguimiento;
}

export interface CompanyCreateResult extends Company {
  duplicate_candidates?: { company_id: number; score: string; [key: string]: unknown }[];
}

export interface Contact {
  id: number;
  company_id: number;
  full_name: string | null;
  position: string | null;
  email: string | null;
  whatsapp_e164: string | null;
  phone: string | null;
  is_primary: boolean;
  email_valid: boolean;
}

export interface ContactIn {
  full_name?: string | null;
  position?: string | null;
  email?: string | null;
  whatsapp_e164?: string | null;
  phone?: string | null;
  is_primary?: boolean;
}

export interface Rubro {
  id: number;
  name: string;
  priority: number;
  active: boolean;
}

export interface Lead {
  id: number;
  code: string;
  company_id: number;
  contact_id: number | null;
  executive_id: number | null;
  stage: Seguimiento;
  origin: string | null;
  message: string | null;
  first_contact_at: string | null;
  last_activity_at: string | null;
  next_action_at: string | null;
  discard_reason: string | null;
  items: LeadItem[];
}

export interface LeadItem {
  id: number;
  lead_id?: number;
  stand_id: number | null;
  stand_code?: string | null;
  stand_location?: string | null;
  stand_status?: StandStatus | null;
  stand_hold_expires_at?: string | null;
  package_id: number | null;
  package_name?: string | null;
  list_price: string | null;
  final_price: string | null;
  discount_pct: string | null;
  price_snapshot?: Record<string, unknown> | null;
}

export interface Activity {
  id: number;
  lead_id: number;
  company_id: number | null;
  user_id: number | null;
  type: 'llamada' | 'whatsapp' | 'correo' | 'reunion' | 'nota' | 'sistema';
  summary: string;
  occurred_at: string;
  next_action_at: string | null;
}

// ---------------------------------------------------------------- Reservas y ventas

export interface Reservation {
  id: number;
  lead_id: number;
  stand_id: number;
  package_id: number | null;
  executive_id: number | null;
  status: string;
  reserved_at: string | null;
  initial_hold_expires_at: string | null;
  negotiation_started_at: string | null;
  negotiation_expires_at: string | null;
  sold_at: string | null;
  expired_at: string | null;
  cancelled_at: string | null;
  total_amount: string | null;
  advance_amount: string | null;
  currency: string | null;
  proof_key: string | null;
  contract_key: string | null;
  price_snapshot: Record<string, unknown> | null;
  notes: string | null;
}

export interface DirectSaleItemIn {
  stand_id: number;
  package_id?: number | null;
  discount_pct?: string | number | null;
  final_price?: string | number | null;
}

// ---------------------------------------------------------------- Importación y duplicados

export interface ImportRowResult {
  id: number;
  row_number: number;
  result: string;
  raw?: Record<string, string> | null;
  detail?: Record<string, unknown> | unknown[] | null;
  approved_at?: string | null;
  rejection_reason?: string | null;
}

export interface ImportOut {
  id: number;
  user_id: number | null;
  filename: string | null;
  total: number;
  ok: number;
  duplicates: number;
  errors: number;
  status: string;
  assignment_mode?: string | null;
  created_at?: string | null;
  reviewed_at?: string | null;
  submitted_by?: { id: number | null; email: string | null; full_name: string | null } | null;
  rows?: ImportRowResult[];
}

export interface DuplicateCandidate {
  id: number;
  company_a: number;
  company_b: number;
  score: string;
  signals: Record<string, unknown> | unknown[] | null;
  status: string;
  resolved_by: number | null;
  resolved_at: string | null;
}

// ---------------------------------------------------------------- Auditoría

export interface AuditEntry {
  id: number;
  actor_user_id: number | null;
  actor_kind: string | null;
  action: string;
  entity: string;
  entity_id: string | number | null;
  diff: Record<string, unknown> | null;
  ip: string | null;
  created_at: string;
}

// ---------------------------------------------------------------- Inicio, alertas y avisos
// Contrato de `docs/03` §3.1, §4.1 y §2 (campana). Las alertas son filas de
// `notifications`; el texto visible lo resuelve la interfaz a partir de `kind`.

export interface NotificationItem {
  id: number;
  kind: string;
  payload: Record<string, unknown> | null;
  channel: string;
  read_at: string | null;
  sent_at: string | null;
}

export interface GlobalSearchResult {
  kind: 'company' | 'contact' | 'lead' | 'stand';
  id: number;
  company_id?: number;
  lead_id?: number;
  stand_id?: number;
  label: string;
  detail: string;
}

export interface AlertsResponse {
  count: number;
  items: NotificationItem[];
  next_cursor?: number | null;
}

export interface DashboardOccupancy {
  total: number;
  by_status: Record<string, number>;
  by_zone: Record<string, Record<string, number>>;
  by_type: Record<string, Record<string, number>>;
  occupied: number;
  goal: number | null;
}

export interface DashboardData {
  occupancy: DashboardOccupancy;
  sales: { sales: number; amount: number; advance: number };
  funnel: Record<string, number>;
  leads_without_first_contact: number;
  load_by_executive: { user_id: number; full_name: string; open_leads: number; sales: number }[];
  duplicates_pending: number;
  inactive: {
    days: number;
    count: number;
    items: { lead_id: number; lead_code: string; company: string; last_activity_at: string | null }[];
  };
  alerts: AlertsResponse;
}

export interface ExecutiveHome {
  cards: {
    active: number;
    new_uncontacted: number;
    proposals: number;
    reservations: number;
    sales: number;
    amount: number;
  };
  sales_goal: number | null;
  today: {
    lead_id: number;
    lead_code: string;
    company: string;
    next_action_at: string | null;
    overdue: boolean;
  }[];
  inactive: {
    days: number;
    count: number;
    items: { lead_id: number; lead_code: string; company: string; last_activity_at: string | null }[];
  };
  alerts: AlertsResponse;
}

// ---------------------------------------------------------------- Fase 3: documentos y envíos

// ------------------------------------------------------- Fase 5: reportes (`docs/03` §3.11)

export interface ReportFilters {
  since: string | null;
  until: string | null;
  executive_id: number | null;
  rubro_id: number | null;
  country: string | null;
}

export interface ReportSalesSection {
  count: number;
  amount: number;
  advance: number;
  by_package: { package: string; sales: number; amount: number }[];
  by_executive: { user_id: number; full_name: string; sales: number; amount: number }[];
  by_rubro: { rubro_id: number | null; name: string; sales: number; amount: number }[];
}

export interface ReportExecutiveRow {
  user_id: number;
  full_name: string;
  opportunities: number;
  open_leads: number;
  first_contact_hours: number | null;
  sales: number;
  sales_amount: number;
  sales_goal: number | null;
}

export interface ReportData {
  filters: ReportFilters;
  occupancy: DashboardOccupancy;
  sales: ReportSalesSection;
  funnel: Record<string, number>;
  origins: Record<string, number>;
  executives: ReportExecutiveRow[];
}

/** Archivos en R2 (`docs/08`): llave guardada y URL firmada de lectura. */
export interface FileUploadOut {
  key: string;
  url: string;
  content_type?: string;
}

/** Salida de `POST /imports/parse` (`.csv` o `.xlsx`, `docs/03` §3.2). */
export interface ImportParseOut {
  filename: string | null;
  headers: string[];
  rows: string[][];
}

/** «Mis reportes» (`docs/03` §4.5): solo la cartera del ejecutivo. */
export interface ExecutiveReportData {
  occupancy: DashboardOccupancy;
  sales: ReportSalesSection;
  funnel: Record<string, number>;
  origins: Record<string, number>;
  sales_goal: number | null;
}

export type DocumentKind =
  | 'constancia'
  | 'invitacion'
  | 'invitacion_comercial'
  | 'propuesta'
  | 'contrato'
  | 'nutricion';

export type DocumentStatus = 'generado' | 'enviado' | 'anulado';

export interface TemplateBlock {
  id: string | number;
  tipo: 'texto' | 'texto_formato' | 'clausula';
  contenido: string;
  locked: boolean;
}

export interface TemplateVersionOut {
  id: number;
  template_id: number;
  version: number;
  subject: string | null;
  body: TemplateBlock[] | Record<string, unknown> | string | null;
  variables_used: string[] | Record<string, unknown> | null;
  approved_by: number | null;
}

export type TemplateKind = DocumentKind;
export type TemplateStatus = 'borrador' | 'activa' | 'archivada';

export interface TemplateOut {
  id: number;
  kind: TemplateKind;
  name: string;
  channel: 'pdf' | 'correo_texto';
  layout_ref: string | null;
  is_default: boolean;
  status: TemplateStatus;
  current_version_id: number | null;
  current_version?: TemplateVersionOut | null;
}

export interface DocumentLineIn {
  stand_id: number;
  package_id?: number | null;
  discount_pct?: number | string | null;
  final_price?: number | string | null;
}

export interface BlockEditIn {
  id: string | number;
  contenido: string;
}

export interface DocumentCreateIn {
  template_id: number;
  company_id: number;
  contact_id?: number | null;
  lead_id?: number | null;
  lines?: DocumentLineIn[];
  edited_blocks?: BlockEditIn[];
}

export interface DocumentOut {
  id: number;
  kind: DocumentKind;
  code: string;
  company_id: number;
  contact_id: number | null;
  lead_id: number | null;
  template_version_id: number | null;
  status: DocumentStatus;
  created_by_kind: 'usuario' | 'sistema';
  created_by: number | null;
  created_at: string | null;
  sent_at: string | null;
  data_snapshot: {
    asunto?: string;
    cuerpo_html?: string;
    contexto?: Record<string, unknown>;
    lineas?: Array<{ stand_id: number; stand_code: string; package_id: number | null }>;
    [key: string]: unknown;
  } | null;
}

export interface SendDocumentResult {
  document_id: number;
  status: DocumentStatus;
  outbound_id: number | null;
  to: string;
  subject: string;
}

export type OutboundStatus =
  | 'en_cola'
  | 'enviando'
  | 'enviado'
  | 'fallido'
  | 'cancelado'
  | 'omitido';

export interface OutboundMessageOut {
  id: number;
  kind: 'invitacion' | 'constancia' | 'documento' | 'nutricion' | 'interno';
  to_address: string;
  subject: string;
  status: OutboundStatus;
  scheduled_at: string | null;
  sent_at: string | null;
  error: string | null;
  attempts: number;
  company_id: number | null;
  contact_id: number | null;
  lead_id: number | null;
  document_id: number | null;
  reply_to: string | null;
}

export interface SuppressionItem {
  id: number;
  kind: 'email' | 'dominio' | 'telefono';
  value: string;
  reason: string | null;
  source: string | null;
}

export interface SenderAccountOut {
  id: number;
  email: string;
  status: string;
  daily_cap: number | null;
}

export interface InviteResult {
  invitadas: number;
  omitidas: Array<{ company_id: number; motivo: string }>;
}
