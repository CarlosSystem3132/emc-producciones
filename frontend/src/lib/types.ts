/**
 * Tipos de las respuestas de la API. Se derivan de los esquemas Pydantic de
 * `backend/app/modules/*/schemas.py` (formas exactas de respuesta).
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

/** `POST /v1/public/requests` (201). */
export interface PublicRequestOut {
  code: string;
  expires_at: string | null;
  executive: PublicExecutive;
  constancia_url?: string | null;
  whatsapp_url?: string | null;
  stands?: PublicRequestStandOut[];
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
  seguimiento: Seguimiento | null;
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
}

export interface LeadItem {
  id: number;
  lead_id: number;
  stand_id: number | null;
  package_id: number | null;
  list_price: string | null;
  final_price: string | null;
  discount_pct: string | null;
  price_snapshot: Record<string, unknown> | null;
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
  sold_at: string | null;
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
  row_number: number;
  result: string;
  detail?: Record<string, unknown> | unknown[] | null;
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
  alerts: AlertsResponse;
}

// ---------------------------------------------------------------- Fase 3: documentos y envíos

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

// ---------------------------------------------------------------------- Chat (Fase 4)

/** Acción de interfaz que propone el chat (`docs/03` §1.4, `docs/06` AF-06). */
export type ChatAction =
  | 'abrir_formulario'
  | 'ver_plano'
  | 'ver_paquetes'
  | 'hablar_ejecutivo'
  | 'ninguna';

export interface ChatReplyOut {
  respuesta: string;
  intencion: string;
  accion_ui: ChatAction;
  conversation_id: number;
  derivada: boolean;
  sugerencias: string[];
}

export interface FaqItemOut {
  id: number;
  question: string;
  answer: string;
  keywords: string[];
  language: string;
  active: boolean;
}

export interface FaqTestResult {
  id: number;
  matched: boolean;
  rank: number;
  answer: string;
  best: { id: number; question: string } | null;
}

export interface LlmProviderOut {
  id: number;
  name: 'gemini' | 'groq' | 'openrouter';
  enabled: boolean;
  priority: number;
  models: Record<string, string>;
  status: string | null;
  paused_until: string | null;
  has_key: boolean;
}

export interface LlmProviderTestResult {
  id: number;
  name: string;
  ok: boolean;
  detail: string;
}

export interface ChatReglas {
  tono: string;
  temas_permitidos: string[];
  temas_prohibidos: string[];
  datos_nunca_revela: string[];
}

export interface ChatLimites {
  max_caracteres: number;
  mensajes_por_ip: number;
  ventana_minutos: number;
}

export interface ChatConfig {
  habilitado: boolean;
  prompt: string;
  reglas: ChatReglas;
  limites: ChatLimites;
  mensaje_sin_ia: string;
}

export interface ChatMessageOut {
  id: number;
  role: 'usuario' | 'asistente' | 'sistema';
  content: string;
  provider: string | null;
  model: string | null;
  created_at: string | null;
}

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

export interface ToLeadIn {
  empresa: string;
  correo: string;
  rubro: string;
  pais: string;
  whatsapp: string;
}
