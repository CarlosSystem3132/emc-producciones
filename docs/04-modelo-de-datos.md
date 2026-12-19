# Modelo de datos, permisos y API

## Plataforma Comercial EMC Expo El Alto 2027

Versión 1.5 · 16 de diciembre de 2026 · Arquitectura: `02`. Flujos: `06`. Variables de entorno: `08` §5.

---

## 1. Modelo de datos

Convenciones: `uuid` como clave, `timestamptz` UTC, `snake_case`, dinero `numeric(12,2)` con `currency`, baja lógica por estado, estados con `CHECK`, `created_at` y `updated_at` en todas las tablas salvo indicación.

### 1.1 Identidad y configuración

```
users   id PK, email citext UNIQUE, password_hash, full_name,
        role CHECK (admin|ejecutivo),
        status CHECK (activo|bloqueado|inactivo),
        failed_logins int, locked_until, last_login_at
executive_profiles   user_id PK FK, display_name, job_title, experience, whatsapp_e164,
                     public_email, avatar_key, accepts_assignments bool, sales_goal NULL
refresh_tokens       id PK, user_id FK, token_hash, expires_at, revoked_at, user_agent, ip
password_reset_tokens (sin updated_at)   id PK, user_id FK, token_hash, expires_at, used_at, created_at
                       -- recuperación de contraseña (docs/03 §2): HMAC de un solo uso, 30 min
events               id PK, name, event_date, venue, goals jsonb
sender_accounts      id PK, email, status CHECK (activa|pausada|error), daily_cap NULL,
                     warmup_started_at, n8n_credential   -- la API no guarda contraseñas SMTP
                       -- daily_cap NULL = sin tope diario (`docs/03` §3.8)
audit_log (sin updated_at)   id PK, actor_user_id NULL, actor_kind CHECK (usuario|sistema),
                             action, entity, entity_id, diff jsonb, ip, created_at

organization_settings   key PK, value jsonb, updated_by
  claves: org.profile (incluye nit) · org.legal_fields · hold.minutes (30) · hold.warning_minutes (10) · hold.max_stands (3)
          alerts.new_lead_hours (4) · alerts.inactive_days (7) · business.hours · business.timezone
          automation.window (lunes–sábado 08:00–20:00) · discount.exec_max_pct (0)
          pricing.currency ($us) · pricing.base_per_m2 · pricing.payment_terms · pricing.proposal_validity
          stand.basic_benefits · legal.texts
          invitations.sending (lote, intervalo, ventana 08:30–18:00 lunes–sábado, topes)
          negotiation.minutes (obligatorio antes de producción) · negotiation.warning_minutes (10)
          document.page (letter|A4, por defecto letter)
          chat.config (mensaje de respaldo y límites)
```

### 1.2 Inventario

```
zones   id PK, name UNIQUE CHECK (este|oeste|norte|sur)

stands  id PK, code UNIQUE, zone_id FK, type CHECK (interior|exterior),
        area_m2 numeric(6,2) DEFAULT 9, price_per_m2 numeric(10,2), currency,
        status CHECK (disponible|bloqueado_temporal|reservado|vendido) DEFAULT 'disponible',
        enabled bool DEFAULT true, hold_expires_at NULL, held_by_lead_id NULL,
        map_ref, location_label NULL, -- ranura y rótulo descriptivo del plano SVG
        notes

packages  id PK, name, description text NULL, price numeric(12,2), currency, benefits jsonb,
          applies_to CHECK (interior|exterior|ambos), active bool, sort_order
          -- un paquete = un stand; el precio reemplaza al del stand

stand_events (sin updated_at)   id PK, stand_id FK, from_status, to_status,
                                actor_kind, actor_id NULL, lead_id NULL, reason, created_at
```

El precio del stand es `area_m2 × price_per_m2`. Stands y paquetes se crean, editan y habilitan desde el panel; el sitio los lee de la API.

### 1.3 Comercial

```
rubros   id PK, name UNIQUE, priority, active bool

companies  id PK, legal_name, normalized_name, rubro_id FK, country, department NULL, city NULL,
           tax_id NULL, website NULL, social jsonb,
           origin CHECK (carga_ejecutivo|carga_admin|web|chat|whatsapp),
           owner_executive_id NULL FK users,
           contact_status CHECK (con_contacto|sin_contacto),
           do_not_contact bool DEFAULT false,
           status CHECK (prospecto|en_gestion|cliente|descartada) DEFAULT 'prospecto',
           invited_at NULL, created_at, created_by

contacts   id PK, company_id FK, full_name NULL, position NULL, email citext NULL,
           whatsapp_e164 NULL, phone NULL, is_primary bool, email_valid bool DEFAULT true

leads      id PK, code UNIQUE (EMC-00001), company_id FK, contact_id FK NULL, executive_id FK NULL,
           stage CHECK (nuevo|contactado|interesado|propuesta_enviada|negociacion|reservado|vendido|descartado),
           origin, message, first_contact_at NULL, last_activity_at, next_action_at NULL, discard_reason NULL

lead_items  id PK, lead_id FK, stand_id FK, package_id FK NULL,
            list_price numeric, final_price numeric, discount_pct numeric(5,2),
            price_snapshot jsonb   -- {stand_price, package_price, applied_price, currency}

activities  id PK, lead_id FK NULL, company_id FK, user_id NULL,
            type CHECK (llamada|whatsapp|correo|reunion|nota|sistema), summary, occurred_at, next_action_at NULL

reservations  id PK, lead_id FK, stand_id FK, package_id FK NULL, executive_id FK,
              status CHECK (bloqueo_temporal|en_negociacion|reservado|vendido|expirada|cancelada),
              reserved_at, initial_hold_expires_at NULL, negotiation_started_at NULL,
              negotiation_expires_at NULL, sold_at NULL, expired_at NULL, cancelled_at NULL,
              total_amount NULL, advance_amount NULL, currency, proof_key NULL, contract_key NULL,
              price_snapshot jsonb, notes

reservation_extensions id PK, reservation_id FK, old_expires_at, new_expires_at,
                      reason, actor_user_id FK, created_at

assignment_history  id PK, lead_id FK, from_executive NULL, to_executive,
                    reason CHECK (auto|manual|reasignacion_masiva|bloqueo_ejecutivo), by_user NULL,
                    created_at   -- momento de la selección: alimenta el cursor rotativo (§3)

duplicate_candidates  id PK, company_a FK, company_b FK, score, signals jsonb,
                      status CHECK (pendiente|vinculado|distinto|fusionado), resolved_by NULL, resolved_at
imports / import_rows  id PK, user_id, filename, total, ok, duplicates, errors, status CHECK (procesando|pendiente_aprobacion|aprobada|rechazada|parcial), assignment_mode NULL (equitativa|ejecutivo_especifico|sin_asignar), submitted_by_exec_id NULL, reviewed_by NULL, reviewed_at NULL, created_at (fecha de la carga, `0017`) / filas con resultado individual CHECK (pendiente|aprobada|rechazada|duplicada|error), approved_at NULL, rejection_reason NULL
suppression_list  id PK, kind CHECK (email|dominio|telefono), value, reason, source, created_by, UNIQUE (kind, value)
```

**Seguimiento de la empresa** (columna y filtro de los paneles), derivado:

| Valor | Condición |
|---|---|
| `sin_seguimiento` | Sin oportunidad, sin actividad e `invited_at` nulo |
| `invitada` | `invited_at` informado y sin oportunidad ni actividad |
| `nuevo` … `descartado` | Etapa de su oportunidad abierta más avanzada (o la última cerrada) |

### 1.4 Documentos y mensajes

```
templates  id PK, kind CHECK (constancia|invitacion|invitacion_comercial|propuesta|contrato|nutricion),
           name, channel CHECK (pdf|correo_texto), layout_ref NULL, is_default bool,
           status CHECK (borrador|activa|archivada), current_version_id NULL
template_versions  id PK, template_id FK, version, subject NULL, body, variables_used jsonb,
                   created_by, approved_by NULL, UNIQUE (template_id, version)
  -- body: bloques {id, tipo (texto|texto_formato|clausula), contenido, locked}
  -- publicar una versión = aprobarla: queda disponible para todos los ejecutivos
layouts    id PK, name, theme jsonb, version   -- HTML y CSS en templates/layouts/expoinco/

documents  id PK, kind, lead_id NULL, company_id FK, contact_id NULL, template_version_id FK,
           data_snapshot jsonb, edited_blocks jsonb NULL,
           status CHECK (generado|enviado|anulado), file_key NULL, code UNIQUE,
           created_by_kind CHECK (usuario|sistema), created_by NULL, created_at, sent_at NULL

outbound_messages  id PK, company_id FK, contact_id NULL, lead_id NULL, document_id NULL,
                   kind CHECK (invitacion|constancia|documento|nutricion|interno),
                   to_address, subject, body, from_address, reply_to, sender_account_id NULL,
                   status CHECK (en_cola|enviando|enviado|fallido|cancelado|omitido),
                   scheduled_at, sent_at, error, attempts DEFAULT 0,
                   claim_token NULL, claimed_at NULL, idempotency_key UNIQUE

idempotency_keys  key PK, response jsonb, created_at
                  -- respuesta de POST público bajo el mismo Idempotency-Key

notifications  id PK, user_id FK, kind, payload jsonb, channel CHECK (panel|correo),
               dedup_key UNIQUE NULL, read_at NULL, sent_at NULL
automation_runs  id PK, workflow, status CHECK (ok|error), processed, detail jsonb, started_at, finished_at, created_at

inbound_messages  id PK, message_id UNIQUE, in_reply_to NULL, references_header NULL,
                  from_address, to_address, subject, body_text, received_at,
                  company_id NULL FK, contact_id NULL FK, lead_id NULL FK,
                  assigned_executive_id NULL FK users, status CHECK (correlacionado|revision|procesado|duplicado),
                  raw_key NULL, processed_at NULL
```

Las alertas son filas de `notifications` con `dedup_key`; las de sistema se crean para cada administrador. El `payload` incluye las referencias (`company_id`, `lead_id`, `stand` o `reservation_id`) necesarias para abrir el recurso desde el panel cuando aplique.

### 1.5 Chat

```
conversations  id PK, session_id, lead_id NULL, intent, status CHECK (abierta|derivada|cerrada),
               created_at, updated_at
chat_messages  id PK, conversation_id FK, role CHECK (usuario|asistente|sistema), content,
               created_at   -- sin updated_at
faq_items      id PK, question, answer, keywords text[], language DEFAULT 'es', active, search tsvector
```

`conversations` y `chat_messages` llevan `created_at` porque el panel lista las
conversaciones con su fecha y muestra la transcripción en orden (`docs/03` §3.10);
los mensajes no se editan, así que no llevan `updated_at` (mismo criterio que
`audit_log`, §1.1). `faq_items.search` se calcula al guardar con
`to_tsvector('spanish', …)` desde `faq/service.py`. El chat es solo FAQ
(`06` AF-06).

### 1.6 Índices mínimos

`stands (status, hold_expires_at)` · `companies` gin `normalized_name` trgm y `(owner_executive_id, status)` · `contacts (lower(email))`, `(whatsapp_e164)` · `leads (executive_id, stage)`, `(last_activity_at)` · `outbound_messages (status, scheduled_at)`, `(idempotency_key)` UNIQUE · `notifications (dedup_key)` UNIQUE · `activities (company_id, occurred_at DESC)` · `faq_items` gin `search` · `audit_log (entity, entity_id, created_at DESC)`.

### 1.7 Reglas de integridad

- Un stand tiene a lo sumo una reserva activa: índice único parcial en `reservations (stand_id) WHERE status IN ('bloqueo_temporal','en_negociacion','reservado','vendido')`.
- Un lead puede quedar sin ejecutivo solo si no existen candidatos elegibles; en ese caso se genera alerta crítica y la asignación queda pendiente de administración.
- `do_not_contact = true` impide insertar `invitacion` y `nutricion` en `outbound_messages`.
- Toda transición de stand escribe `stand_events` y `audit_log` en la misma transacción.
- Los precios se copian a `price_snapshot` al ofrecer, reservar o vender.

### 1.8 Regla de precio

```
precio_lista    = package.price                        si hay paquete (reemplaza al del stand)
                = stand.area_m2 × stand.price_per_m2   si no hay paquete (beneficios básicos)
precio_final    = precio_lista − descuento             (editable al generar el documento)
descuento_pct   = (precio_lista − precio_final) / precio_lista
total_lead      = suma de precio_final de sus líneas
```

- Cada paquete es individual: una línea = un stand + un paquete opcional.
- El paquete incluye el stand; nunca se suman.
- Un paquete solo se elige si `applies_to` admite el tipo del stand.
- El ejecutivo puede dejar `descuento_pct` hasta `discount.exec_max_pct`; sobre el tope solo el administrador.
- Cambiar precios o paquetes no altera lo ya ofrecido (`price_snapshot`).

---

## 2. Estados del stand

| De | A | Quién | Efecto |
|---|---|---|---|
| Disponible | Bloqueado temporal | Sistema (formulario web) | `hold_expires_at = now + 30 min` |
| Bloqueado temporal | Disponible | Sistema (expiración) o ejecutivo | Si expiró, correo N1 |
| Bloqueado temporal | Reservado | Ejecutivo asignado, «Iniciar negociación» | `hold_expires_at = NULL`; reserva `en_negociacion`; inicia `negotiation_expires_at` |
| Disponible | Reservado | Ejecutivo | Reserva directa: inicia negociación con `negotiation.minutes` y crea reserva `en_negociacion` |
| Reservado | Vendido | Ejecutivo o administrador | Exige monto; comprobante si hay anticipo |
| Reserva en negociación | Reserva confirmada | Ejecutivo asignado, «Confirmar reserva» | Reserva `en_negociacion` → `reservado`; limpia `negotiation_expires_at`; lead → `reservado`; el stand permanece ocupado |
| Disponible | Vendido | Administrador (venta directa) | Crea o reutiliza empresa; lead en Vendido; reserva `vendido`; auditado |
| Reservado | Disponible | Sistema al vencer negociación, o ejecutivo/admin al cancelar | Reserva `expirada` por vencimiento o `cancelada` por acción manual; el lead permanece en CRM |
| Vendido | Disponible | Administrador, con motivo | Cancelación auditada |

Toda otra transición lanza un error de dominio. Además, el administrador puede inhabilitar un stand (`enabled = false`) si no tiene reserva activa.

## 3. Asignación equitativa

1. Candidatos: ejecutivos `activo`, con `accepts_assignments` y WhatsApp válido.
2. Carga = cantidad de empresas propiedad del ejecutivo con estado `prospecto`, `en_gestion` o `cliente`. No se cuentan leads.
3. Menor cantidad de empresas activas; empate por cursor rotativo persistente (el menos recientemente seleccionado).
4. `pg_advisory_xact_lock` evita asignaciones simultáneas; se registra en `assignment_history`.
5. Empresa sin propietario: queda a nombre del ejecutivo asignado; sus solicitudes siguientes van a él.
6. Ejecutivo bloqueado o desactivado: sus oportunidades abiertas quedan marcadas para reasignación y se alerta al administrador.
7. Sin candidatos: lead sin asignar y alerta crítica.

## 4. Duplicados

Señales: correo exacto, teléfono o WhatsApp normalizado, razón social normalizada (sin tildes ni S.R.L., S.A., LTDA…), similitud `pg_trgm` > 0,85 y NIT. Resultado: fila en `duplicate_candidates`; decide el administrador; nunca se fusiona automáticamente. Si la empresa ya pertenece a un ejecutivo y llega una solicitud pública, el lead va a ese ejecutivo y se avisa al administrador.

---

## 4.1 Importaciones con aprobación

`imports` registra el archivo, autor, resumen y estado global. `import_rows` conserva cada fila original normalizada, el resultado de validación, el candidato duplicado, la decisión administrativa y el motivo de rechazo. Cuando `user_id` corresponde a un ejecutivo, la importación se **presenta** con `POST /imports/{id}/submit` y queda en `pendiente_aprobacion` (estado inicial de la carga ya presentada; la presentación es idempotente); no se insertan empresas finales ni mensajes de invitación. La aprobación individual o masiva crea solo filas nuevas y asigna `owner_executive_id` al ejecutivo remitente. Las filas duplicadas nunca crean una segunda empresa ni disparan invitaciones. Para cargas del administrador, el modo de asignación se guarda en la importación: `equitativa`, `ejecutivo_especifico` o `sin_asignar`.

## 4.2 Negociación y vencimientos

La reserva tiene dos plazos excluyentes: `initial_hold_expires_at` para el bloqueo web inicial y `negotiation_expires_at` después de que el ejecutivo inicia negociación. Cuando el cliente confirma formalmente, la reserva pasa a `reservado` y se limpia el vencimiento de negociación; el stand permanece ocupado hasta venta o cancelación. La transición a `en_negociacion` limpia `stands.hold_expires_at`, registra `negotiation_started_at` y fija `negotiation_expires_at = now() + negotiation.minutes`. El valor `negotiation.minutes` debe existir y ser positivo antes de activar reservas en producción. `negotiation.warning_minutes` define el aviso previo (10 minutos por defecto). Los cambios de stand durante una negociación conservan el mismo vencimiento y no reinician el plazo. El administrador puede extender el plazo una sola vez por acción explícita, con motivo, usuario y auditoría; se registra cada extensión en una tabla `reservation_extensions` (id, reservation_id, old_expires_at, new_expires_at, reason, actor_user_id, created_at).

Al vencer, la API transiciona únicamente la reserva `en_negociacion` a `expirada`, libera el stand, escribe `stand_events` y `audit_log`, crea actividad de sistema y notifica al ejecutivo y administrador. Una reserva `reservado` confirmada por el cliente no tiene vencimiento de negociación. El lead no se descarta ni elimina. Una reserva expirada no ocupa el índice único parcial de reservas activas.

## 4.3 Correo entrante centralizado

`inbound_messages` conserva el identificador SMTP/IMAP (`message_id`), cabeceras de respuesta, remitente, destinatario, cuerpo saneado y claves de almacenamiento para adjuntos si se habilitan. La API correlaciona `In-Reply-To`/`References` con mensajes salientes, contacto y empresa. Si existe un único resultado confiable, se vincula al lead y ejecutivo propietario; si no, queda `revision` y se notifica a administración. n8n solo obtiene y entrega el correo, no asigna propietarios. Todo correo saliente fija `from_address` y `reply_to` al buzón central configurado.

## 4.4 Instantáneas y constancia

`documents.data_snapshot` incluye por cada línea: stand, zona, tipo, área, paquete, precio de lista, descuento, precio aplicado y moneda. La constancia de solicitud usa el mismo snapshot. El enlace de descarga se firma con expiración y no sustituye la autenticación de paneles. El correo automático de confirmación incluye el enlace seguro, no el PDF adjunto.

## 5. Permisos

| Recurso | Administrador | Ejecutivo | Público |
|---|---|---|---|
| Empresas, contactos, leads, reservas | Todo | Solo propios | — |
| Venta directa | Sí | — | — |
| Stands y plano | Edita | Lee; sin clientes ajenos | 3 estados |
| Paquetes | Edita | Lee | Activos |
| Plantillas y tema | Edita y publica | Usa las publicadas | — |
| Documentos | Todos | Solo de su cartera | — |
| Descuento sobre el tope | Sí | — | — |
| Envíos y exclusión | Todo | Invitar su cartera | — |
| Chat, FAQ, ajustes | Todo | — | — |
| Reportes | Todos | Solo los suyos | — |
| Auditoría | Lee | — | — |

**Propio:** empresa con `owner_executive_id` del ejecutivo; lead, reserva y documentos con `executive_id` o empresa propia. El filtro se aplica en una única capa de repositorio; cada recurso nuevo exige pruebas negativas entre ejecutivos.

---

## 6. API

Prefijo `/v1`. Errores `application/problem+json` con `code` estable. Paginación por cursor. POST públicos con `Idempotency-Key`. OpenAPI generado; el cliente TypeScript se genera desde él.

### 6.1 Público (`/v1/public`, Turnstile y límite de tasa)

| Método | Ruta | Descripción |
|---|---|---|
| GET | `/stands` | Código, zona, tipo, área, precio, beneficios básicos y estado público (`disponible`, `reservado`, `vendido`), con ETag |
| GET | `/packages` | Paquetes activos con descripción, precio y beneficios |
| GET | `/event` | Datos públicos del evento, incluido `limits.max_stands_per_request` (`hold.max_stands`) y `aviso_datos` (texto legal configurable por el administrador) |
| GET | `/rubros` | Rubros activos para el campo «Rubro» del formulario (incluye «Otro») |
| POST | `/requests` | Cuerpo: `empresa`, `correo`, `rubro`, `pais`, `whatsapp`, opcional `origin` (`web`\|`whatsapp`\|`chat`, por defecto `web`), opcional `conversation_id` (vincula la conversación del chat, AF-06) y, opcional, stands con opción de compra. Crea empresa, contacto y lead; asigna si hay candidato elegible; bloquea si hay stands; devuelve código, expiración, ejecutivo o canal general EMC y enlaces (`constancia`, `wa.me`) |
| GET | `/requests/{code}/constancia` | PDF por URL firmada |
| POST | `/requests/{code}/constancia-link` | Recupera la constancia por código **y correo de la solicitud** (límite de tasa; 404 idéntico exista o no el código) |
| POST | `/chat` | Mensaje del chat (solo FAQ); devuelve la respuesta o el mensaje de respaldo y la acción de interfaz (formulario o WhatsApp) |

### 6.2 Autenticación (`/v1/auth`)

`POST /login`, `/refresh`, `/logout`, `GET /me`, `POST /password/change`, `/password/forgot`, `/password/reset`.

`/password/forgot` responde siempre igual (202) exista o no el correo; encola el
enlace en `outbound_messages` con clave `password-reset:{hash}`. `/password/reset`
consume el token (un solo uso, 30 minutos), aplica la política de contraseña y
revoca los refrescos del usuario.

### 6.3 Administrador (`/v1/admin`)

| Grupo | Rutas |
|---|---|
| Usuarios y ejecutivos | `GET/POST /users`, `PATCH /users/{id}`, `POST /users/{id}/block`, `/unblock`, `/deactivate`, `/reset-password`; `GET /executives` (carga y métricas), `PATCH /executives/{id}/profile`; `POST /assignment/redistribute` |
| Ajustes | `GET/PUT /settings/{key}`, `GET/POST /rubros`, `PATCH /rubros/{id}`, `GET/PUT /event`, `GET /sender-accounts`, `PUT /sender-accounts/{id}`, `POST /sender-accounts/{id}/test` |
| Inventario | `GET/POST /stands`, `PATCH /stands/{id}`, `POST /stands/{id}/transition`, `GET /stands/{id}/events`, `POST /stands/bulk-price`, `GET/POST /zones`, `PATCH /zones/{id}` (sin `DELETE`: la baja del stand es «Inhabilitar» y la zona la referencian stands); `GET/POST /packages`, `PATCH/DELETE /packages/{id}`, `POST /packages/reorder` («Reordenar») |
| Empresas | `GET /search` (búsqueda global por empresa, contacto, oportunidad y código de stand; respeta cartera por rol), `GET/POST /companies` (filtro `seguimiento`), `PATCH /companies/{id}`, `GET /companies/{id}/contacts`, `GET /companies/{id}/history`, `POST /companies/{id}/do-not-contact`, `POST /companies/bulk-do-not-contact` (AF-09), `POST /companies/bulk-reassign`, `POST /companies/invite` |
| Importación | `POST /imports`, `POST /imports/parse`, `GET /imports/{id}`, `POST /imports/{id}/confirm` (solo carga administrativa), `GET /imports/template`, `GET /imports/pending`, `POST /imports/{id}/rows/{row_id}/approve`, `/reject`, `POST /imports/{id}/approve-batch`, `/reject-batch` |
| Duplicados | `GET /duplicates`, `POST /duplicates/{id}/resolve` (`vincular`, `distinto`, `fusionar`, `revision`) |
| Oportunidades | `GET /leads` (incluye `items`: stands y paquetes elegidos), `GET /leads/{id}`, `POST /leads/{id}/reassign`, `POST /leads/{id}/change-stand`, `POST /leads/{id}/add-stand`; mismas acciones que `/v1/exec/leads/{id}/*` sin filtro de propietario |
| Reservas | `GET /reservations` (filtro `status`), `POST /reservations/{id}/start-negotiation`, `POST /reservations/{id}/confirm` (cliente confirmó formalmente; limpia el vencimiento), `POST /reservations/{id}/extend-negotiation` (solo admin, motivo y nuevo vencimiento), `POST /reservations/{id}/sell` (con `currency`, `proof_key`, `contract_key`), `/release`, `/cancel`, `POST /reservations/direct-sale` (con `company` nueva, `currency`, `sale_date`, `proof_key`, `contract_key`) |
| Plantillas | `GET/POST /templates`, `PATCH /templates/{id}` (nombre), `GET/POST /templates/{id}/versions`, `POST /templates/{id}/publish`, `/preview`, `/duplicate`, `/archive`, `/restore-version`, `/default`, `GET /templates/variables` (lista blanca de `07` §5). «Tema y marca» usa `GET/PUT /settings/templates.theme` |
| Documentos | `GET /documents`, `POST /documents`, `POST /documents/{id}/send`, `/void`, `GET /documents/{id}/download` |
| Envíos y respuestas | `GET /outbound` (filtros `status`, `kind`, `company_id`), `POST /outbound/{id}/cancel`, `GET/POST/DELETE /suppression`, `GET /inbound` (bandeja), `GET /inbound/{id}`, `POST /inbound/{id}/resolve` (correlación manual) |
| Archivos | `POST /files` (multipart: `file` + `purpose` = `comprobante`\|`contrato`\|`avatar`\|`logo`; máx. 10 MB), `GET /files/url?key=` (URL firmada de lectura). El administrador puede leer todos; el ejecutivo solo su avatar y comprobantes/contratos de sus reservas. Sin R2 configurado responde `storage_not_configured` (`docs/08`) |
| Chat (solo FAQ) | `GET/PUT /chat/config` (mensaje de respaldo y límites), CRUD `/faq` y `POST /faq/{id}/test` («Probar»), `GET /conversations`, `GET /conversations/{id}`, `POST /conversations/{id}/to-lead` |
| Notificaciones | `GET /notifications` (filtro `unread`), `POST /notifications/{id}/read` — las suyas, para la campana |
| Otros | `GET /dashboard` (filtros `since`/`until`; incluye `duplicates_pending` e `inactive`), `GET /alerts`, `GET /reports` (filtros `since`, `until`, `executive_id`, `rubro_id`, `country`), `GET /backup` (respaldo manual en XLSX, `03` §3.12), `GET /audit` |

`POST /users` exige que el administrador envíe la contraseña inicial de la
cuenta. El usuario puede iniciar sesión con ella inmediatamente; la API no
marca cuentas para cambio obligatorio. `POST /users/{id}/reset-password`
devuelve `new_password`, que también funciona de inmediato.

### 6.4 Ejecutivo (`/v1/exec`, solo datos propios)

| Grupo | Rutas |
|---|---|
| Inicio | `GET /home`, `GET /notifications`, `POST /notifications/{id}/read` |

`GET /home` entrega las tarjetas, la meta, «Hoy» y las alertas (`docs/03` §4.1);
`GET /notifications` y `POST /notifications/{id}/read` son las mismas rutas que
las del administrador: cada usuario solo ve y marca las suyas. Las importaciones presentadas por ejecutivos se consultan por `GET /imports/{id}`; no existe ruta ejecutiva para aprobarlas.
| Empresas | `GET /search` (búsqueda global por empresa, contacto, oportunidad y código de stand; respeta cartera por rol), `GET/POST /companies` (filtro `seguimiento`), `PATCH /companies/{id}`, `GET /companies/{id}/contacts`, `GET /companies/{id}/history`, `GET /companies/{id}/outbound`, `POST /companies/{id}/do-not-contact`, `POST /companies/bulk-do-not-contact`, `POST /companies/invite` (reenvío explícito), `POST /imports`, `POST /imports/parse`, `GET /imports/{id}`, `POST /imports/{id}/submit` (queda pendiente de aprobación) |
| Oportunidades | `GET /leads` (incluye `items`: stands y paquetes elegidos), `GET /leads/{id}`, `PATCH /leads/{id}`, `GET /leads/{id}/activities` (línea de tiempo), `POST /leads/{id}/activities`, `/first-contact`, `/stage`, `/discard`, `POST /leads/{id}/change-stand`, `POST /leads/{id}/add-stand` |
| Plano y reservas | `GET /stands`, `POST /stands/{id}/reserve` (inicia negociación y plazo configurado), `GET /reservations` (cartera propia), `POST /reservations/{id}/start-negotiation`, `POST /reservations/{id}/confirm`, `POST /reservations/{id}/sell` (con `currency`, `proof_key`, `contract_key`), `/release` |
| Documentos | `GET /documents`, `GET /templates` (solo publicadas), `POST /templates/{id}/preview`, `POST /documents`, `POST /documents/{id}/send`, `GET /documents/{id}/download` |
| Perfil, reportes y archivos | `GET/PUT /profile`, `GET /reports` («Mis reportes»: ocupación general, cartera propia y meta), `GET /backup` (respaldo manual de su cartera en XLSX, `03` §4.5), `POST /files` (`comprobante`, `contrato`, `avatar`), `GET /files/url?key=` |

«Cambiar contraseña» de los dos roles es `POST /v1/auth/password/change` (§6.2); no existe una ruta propia bajo `/v1/exec`.

**Stands de la oportunidad.** `GET /leads` y `GET /leads/{id}` devuelven `items`
(`lead_items`): los stands elegidos en la solicitud web o añadidos desde el panel,
cada uno con `stand_id`, `stand_code`, `stand_status`, `stand_hold_expires_at`,
`package_id`, `package_name` y precios. Dos acciones los gestionan (admin y
ejecutivo, en `/v1/admin` y `/v1/exec`):

- `POST /leads/{id}/change-stand` — cambia el stand de una línea por otro
  **disponible**. El nuevo queda **Reservado** y el anterior **Disponible**; el
  paquete se conserva. No se puede cambiar un stand ya **vendido**.
- `POST /leads/{id}/add-stand` — agrega un stand **disponible** a la oportunidad
  (queda **Reservado**).

Un stand **bloqueado** por otra solicitud (30 min), **reservado** o **vendido** no
puede seleccionarse ni venderse hasta volver a **Disponible**. Las acciones solo
se permiten en oportunidades abiertas (no `vendido` ni `descartado`).

### 6.5 Interna para n8n y Northflank Cron (`/v1/internal`)

Todas exigen `X-Internal-Key` (401 sin ella) y registran ejecuciones en `automation_runs`. Northflank Cron llama `/automation/tick` cada minuto y `/automation/daily` a las 08:00; la API ejecuta las rutinas transaccionales. No hay scheduler crítico dentro del proceso web de Render. n8n llama a `outbound/claim`, descarga los PDF de documentos comerciales y reporta `outbound/{id}/result`; además entrega correo entrante a `/inbound/ingest`.

| Método | Ruta | Cuerpo | Respuesta |
|---|---|---|---|
| POST | `/outbound/claim` | `{limit}` | `[{id, claim_token, to, subject, body, reply_to, sender:{email, n8n_credential}, document_id}]` |
| GET | `/documents/{id}/pdf?claim_token=` | — | `application/pdf` |
| POST | `/outbound/{id}/result` | `{claim_token, status: enviado\|fallido, error}` | `{status, next_attempt_at}` |
| POST | `/automation/tick` | — | `{initial_holds_released, negotiations_expired, warnings_created, requeued, health}` |
| POST | `/automation/daily` | — | `{alerts, cleaned}` |
| POST | `/inbound/ingest` | `{message_id, in_reply_to, references, from, to, subject, body_text}` | `{status, company_id, lead_id, executive_id}` |
| POST | `/alerts/system` | `{workflow, message}` | `{created}` |

`daily` devuelve alertas de inactividad y limpieza. La descarga manual del
respaldo está en el panel (`03` §3.12).

Rutas públicas de salud: `GET /health` (sin base), `GET /ready` (con base) y `GET /health/automation` (valida cola de correo y último latido de Northflank Cron; responde 503 cuando falta una ejecución dentro del umbral, para que el monitor externo avise).

**Webhook API → n8n** (`X-Webhook-Secret`): `outbound-ready` `{count}`.

### 6.6 Eventos de dominio (auditoría)

`lead_creado`, `lead_asignado`, `stand_bloqueado`, `stand_liberado`, `negociacion_iniciada`, `negociacion_avisada`, `negociacion_expirada`, `negociacion_extendida`, `stand_reservado`, `stand_vendido`, `venta_directa_registrada`, `importacion_enviada`, `importacion_aprobada`, `importacion_rechazada`, `correo_entrante_correlacionado`, `documento_generado`, `documento_enviado`, `envio_fallido`.

---

## 7. Chat (solo FAQ, sin IA)

- El chat no usa LLM ni proveedores externos: responde solo desde `faq_items` (búsqueda de texto completo en español) y, sin coincidencia, con el mensaje de respaldo configurado (`chat.config`).
- Ofrece «Déjanos tus datos» (abre el formulario corto, AF-06) y derivar al WhatsApp del ejecutivo; la conversación se vincula al lead cuando se crea (§1.5).
- Capacidad: 20 mensajes por IP cada 10 minutos. El chat solo recibe información pública; nunca datos de clientes; no crea leads ni bloquea stands por sí mismo.

## 8. Seguridad

- Acceso de 15 minutos; refresh rotativo en cookie httpOnly; Argon2id; bloqueo de 15 minutos tras 5 intentos fallidos. El login usa correo y contraseña y abre directamente el panel.
- Rol por ruta; filtro por propietario en repositorio; pruebas negativas.
- Público: Turnstile, honeypot, límite de tasa por IP y correo, tamaño máximo de carga.
- Chat: solo preguntas frecuentes (sin LLM); sin herramientas de escritura; nunca datos de clientes.
- Interna: `X-Internal-Key` en tiempo constante; webhook con `X-Webhook-Secret`; n8n sin acceso a la base; la API nunca abre SMTP; credenciales SMTP solo en n8n.
- Archivos: URL firmada con vencimiento; validación de tipo y tamaño.
- Plantillas: Jinja2 en sandbox con lista blanca; WeasyPrint sin red (`07` §7).
- Auditoría de estados, reasignaciones, publicación de plantillas, descuentos sobre el tope y exportaciones.
- Respaldos: descarga manual XLSX desde el panel, con alcance según el rol (`03` §3.12 y §4.5). No hay respaldos automáticos ni retención de copias en R2.
- CI con `pip-audit` y `npm audit`; HTTPS, cabeceras de seguridad y CORS estricto.


## 7.5 Reglas normativas de versión 1.5

- Empresas activas para reparto: `prospecto`, `en_gestion`, `cliente`; `descartada` no cuenta.
- Estados de reserva válidos: `bloqueo_temporal`, `en_negociacion`, `reservado`, `vendido`, `expirada`, `cancelada` (`docs/04` §1.3). El estado `reservado` del **stand** representa la ocupación temporal durante la negociación; el estado `reservado` de la **reserva** es la confirmación formal del cliente y no vence por temporizador (`docs/04` §4.2, EMC-020).
- El vencimiento de negociación se procesa cada minuto mediante el endpoint interno disparado por Northflank Cron. Nunca depende de n8n ni de un proceso residente en Render Free.
- Los correos usan el buzón central EMC como `From` y `Reply-To`. El correo público del ejecutivo es dato de perfil, no destino automático de respuestas.
- La invitación inicial se encola tras importación administrativa confirmada o aprobación de fila ejecutiva. Se elimina `invitations.mode` y `invitations.wait_hours` como reglas de negocio.
