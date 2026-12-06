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
// Contrato de los endpoints nuevos de Fase 2 (ver reporte): la interfaz degrada
// con elegancia si un campo aún no llega del backend.

export interface HomeData {
  stands?: Partial<Record<StandStatus | 'total', number>>;
  meta?: { objetivo?: number; reservado_vendido?: number; pct?: number };
  ventas?: { count?: number; total_amount?: string | number; advance_amount?: string | number; currency?: string };
  leads?: { total?: number; sin_primer_contacto?: number; por_etapa?: Record<string, number> };
  reservas?: { activas?: number; por_expirar?: number };
  por_ejecutivo?: { executive_id?: number; full_name?: string; oportunidades?: number; ventas?: number }[];
  alertas_count?: number;
  [key: string]: unknown;
}

export interface AlertItem {
  id: string | number;
  kind: string;
  message: string;
  entity?: string | null;
  entity_id?: string | number | null;
  severity?: 'info' | 'warning' | 'critical' | string;
  created_at?: string | null;
  [key: string]: unknown;
}

export interface NotificationItem extends AlertItem {
  read_at?: string | null;
}

export interface AlertsResponse {
  items: AlertItem[];
  next_cursor?: number | null;
}
