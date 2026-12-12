# Flujos de automatización y correo

## Plataforma Comercial EMC Expo El Alto 2027

Versión 1.4 · 3 de diciembre de 2026 · Arquitectura: `02`. API interna: `04` §6.6. Entornos: `08`.

---

## 0. Principios

1. **El backend decide.** Precios, disponibilidad, estados y permisos solo los determina el código. El chat es solo preguntas frecuentes (sin IA).
2. **n8n solo envía el correo.** El scheduler interno `asyncio` del backend programa `tick` y `daily`; n8n solo envía el correo por SMTP. Toda regla vive en la API.
3. **Idempotencia:** cada llamada de n8n y cada paso pueden ejecutarse dos veces sin duplicar efectos (`idempotency_key`, `UNIQUE`, `claim_token`, `dedup_key`).
4. **El seguimiento y los estados no dependen de n8n:** el bloqueo se evalúa por marca de tiempo en cada lectura y el scheduler del backend ejecuta `tick` y `daily` aunque n8n esté caído.
5. **Todo queda registrado:** `audit_log`, `stand_events`, `outbound_messages`, `automation_runs`.

## 1. Qué se automatiza y qué no

| Función | Automatización | Decisión |
|---|---|---|
| Envío de correo desde el correo de EMC | n8n (`dispatch_outbound`) | Necesaria: Render Free bloquea el SMTP |
| Liberar bloqueos vencidos, alertas, invitaciones automáticas | El scheduler del backend programa (`tick`, `daily`); la API ejecuta | Necesaria: no depende de n8n |
| Chat 24/7 | Solo FAQ (sin IA): preguntas frecuentes, «Déjanos tus datos» y WhatsApp | Se mantiene |
| Generar constancias, propuestas, contratos e invitaciones comerciales | Plantillas aprobadas; sin IA | Sin agente |
| Redacción de invitaciones | Plantilla fija; sin IA | Sin agente |

---

## 2. Flujos

### AF-01 Solicitud web (con o sin stands)

**Disparador:** `POST /v1/public/requests`. **Actor:** sistema.
**Precondiciones:** Turnstile válido, límite de tasa, esquema válido (empresa, correo, rubro, país, WhatsApp); de 0 a `hold.max_stands` (3) stands; paquete opcional por stand, aplicable al tipo de stand.

1. Idempotencia: misma `Idempotency-Key` → devuelve la respuesta anterior.
2. Normaliza razón social, correo y WhatsApp (E.164).
3. Abre transacción.
4. Busca empresa (correo, teléfono, nombre normalizado, similitud). Si existe con propietario, lo reutiliza y avisa al administrador; si es dudosa, crea candidato de duplicado sin fusionar.
5. Crea o actualiza contacto (sin nombre) y lead (`EMC-xxxxx`, origen `web`, `whatsapp` o `chat`).
6. Asigna ejecutivo (`04` §3) salvo que la empresa ya tenga propietario.
7. Con stands: bloquea todos en orden ascendente de `id` con el `UPDATE` condicional (todo o nada); si toma un bloqueo vencido, aplica `02` §3. Guarda `lead_items` con `price_snapshot` (`04` §1.8) y escribe `stand_events`.
8. Escribe `activities` (sistema), `audit_log` y la notificación de panel.
9. Con stands: crea la constancia (`generado`; el PDF se genera bajo demanda; en local no se persiste en R2) y deja en `outbound_messages` el correo de confirmación y el aviso al ejecutivo (`en_cola`, `scheduled_at = now()`). Sin stands: encola solo el aviso al ejecutivo.
10. Confirma la transacción, responde 201 con el enlace `wa.me` y avisa a n8n con `outbound-ready`.

**Estados:** stand → Bloqueado temporal; lead → Nuevo.
**Fallos:** conflicto → 409 y rollback total; falla del correo → reintentos (AF-03); n8n detenido → los mensajes quedan `en_cola`.

### AF-02 Tareas programadas (`tick` cada 5 minutos y `daily`)

El scheduler interno del backend (tarea `asyncio` dentro del contenedor de FastAPI) dispara `tick` y `daily` y ejecuta las mismas rutinas que exponen `/v1/internal/tick` y `/v1/internal/daily`; la API ejecuta, deduplica y registra. n8n no participa en las tareas programadas.

**`POST /v1/internal/tick`** (cada 5 min en la ventana operativa):

| Tarea | Regla |
|---|---|
| Liberar bloqueos | Stands `bloqueado_temporal` con `hold_expires_at <= now()` (`FOR UPDATE SKIP LOCKED`): estado → Disponible, limpia `hold_expires_at` y `held_by_lead_id`, escribe `stand_events` (motivo `expiracion`), encola N1 solo cuando exista una plantilla publicada de Fase 3, el contacto tenga correo y no esté en exclusión; notifica al ejecutivo. Si el stand ya pasó a Reservado, no hace nada |
| Alerta «Stand por expirar» | Bloqueo con 20 minutos o más transcurridos; una sola vez por bloqueo. Llega al ejecutivo y al administrador |
| Alerta «Lead sin primer contacto» | Lead Nuevo sin `first_contact_at` tras `alerts.new_lead_hours` (4) **horas laborales** de `business.hours` (`03` §3.12) → ejecutivo y administrador |
| Invitaciones automáticas | Solo con `invitations.mode = automatico` (AF-04) |
| Reposición | Mensajes `enviando` sin resultado tras 10 minutos vuelven a `en_cola` |
| Salud | Compara atraso de la cola de envío y estado de las cuentas de envío; crea alerta de sistema por cada falla (dedup por día). Devuelve `health: ok\|error` |

**`POST /v1/internal/daily`** (08:00, lunes a sábado):

| Tarea | Regla |
|---|---|
| Alerta «Sin actividad» | Oportunidad abierta o reserva con `last_activity_at` > `alerts.inactive_days` (7) → ejecutivo y administrador; **no libera la reserva** |
| Limpieza | Tokens vencidos, enlaces firmados y sesiones de chat antiguas |

El respaldo se descarga manualmente desde el panel (`03` §3.12); `daily` no lo ejecuta.

Las alertas se deduplican con `notifications.dedup_key` (por ejemplo `sin_actividad:{lead}:{fecha}`), incluso con ejecuciones concurrentes.

**Fallos:** el seguimiento y los estados no dependen de n8n: el scheduler del backend ejecuta `tick` y `daily` aunque n8n esté caído y las lecturas muestran los stands como Disponibles al vencer el bloqueo. Los correos pendientes salen cuando n8n vuelve. N1 se encola una sola vez cuando su plantilla de Fase 3 está publicada y existe destinatario.

### AF-03 Envío de correo (`dispatch_outbound`)

**Disparador:** cada minuto en la ventana operativa y webhook `outbound-ready`. Es el **único flujo de envío de correo de n8n** y el único camino de salida de correo: constancia y avisos (AF-01), documentos (AF-05), invitaciones (AF-04), N1 y correos de prueba. `error_notify` solo comunica errores a la API.

1. n8n llama a `POST /v1/internal/outbound/claim`. La API toma los mensajes `en_cola` con `scheduled_at <= now()` (`FOR UPDATE SKIP LOCKED`), los marca `enviando` con un `claim_token` y los entrega.
2. Antes de entregar cada mensaje, la API comprueba exclusión, `do_not_contact` y tope diario; los que no pasan quedan `omitido` o `cancelado`.
3. n8n envía con la credencial SMTP de la cuenta; con `document_id`, descarga el PDF de `GET /v1/internal/documents/{id}/pdf` y lo adjunta. `Reply-To` = correo público del ejecutivo. Invitaciones: texto plano, sin adjuntos ni píxel, con la frase de baja.
4. n8n informa a `POST /v1/internal/outbound/{id}/result`. Éxito → `enviado` (el documento pasa a `enviado`; la empresa a «invitada» si era invitación; la propuesta lleva el lead a «Propuesta enviada»). Fallo → reintento con retroceso de 5, 15 y 45 minutos; luego `fallido` y **aviso al ejecutivo** (`envio_fallido`).
5. **Freno:** con 5 fallos duros seguidos o al superar el tope diario **de la cuenta**, la cuenta pasa a `pausada`, se audita (`sender_account_paused`) y se alerta al administrador (`cuenta_envio_pausada`). El estado vuelve a `activa` cuando el administrador lo decide desde «Envíos».

### AF-04 Invitaciones (automáticas o manuales)

Mismas reglas de envío en ambos modos: lote de 8–12, separación aleatoria de 20–40 minutos, ventana 08:30–18:00 (lunes a sábado), tope diario y calentamiento de la cuenta.

- **Elegibles:** empresa en estado `prospecto`, con correo válido, `do_not_contact = false`, fuera de `suppression_list`, sin oportunidad, sin actividad y sin invitación previa.
- **Automático** (`invitations.mode = automatico`): en cada `tick`, las empresas elegibles con más de `invitations.wait_hours` (24) desde su registro o carga se encolan como `invitacion` con `idempotency_key = invitacion:{empresa}`.
- **Manual:** «Invitar» sobre una selección encola las elegibles de esa selección; las demás se informan con su motivo.
- Con el envío exitoso, `companies.invited_at` queda informado (seguimiento «invitada»).

### AF-05 Generación y envío de un documento

**Disparador:** asistente «Nuevo documento» (administrador o ejecutivo) o sistema (constancia). Sin IA y sin aprobación por documento: la plantilla publicada ya está aprobada.

1. Recibe `company_id`, `contact_id`, plantilla publicada, líneas de stands (con opción de compra, precio final y descuento) o `lead_id`, y los bloques editados.
2. Valida permisos (el ejecutivo solo su cartera) y el descuento: sobre `discount.exec_max_pct` lo rechaza si lo pide un ejecutivo.
3. Reúne los datos (`04` §1.8) y aplica las ediciones (`07` §6): `block_locked`, `block_unknown`, sintaxis no permitida y variables fuera de la lista blanca se rechazan; faltan variables requeridas → error indicando cuál; contrato con cláusulas vacías → error.
4. Renderiza con Jinja2 en sandbox; si no cabe en una hoja, `document_overflow`.
5. Genera el PDF con WeasyPrint (uno a la vez por proceso) y conserva el `data_snapshot`. En desarrollo local el PDF se genera bajo demanda y no se persiste en R2; la integración de almacenamiento se habilita al configurar el entorno de despliegue (`docs/08`). Estado → **generado**.
6. «Descargar PDF»: descarga directa.
7. «Enviar por correo»: solo si el contacto tiene correo. La API valida exclusión, crea `outbound_messages` (`kind = documento`, `document_id`, `scheduled_at = now()`) y avisa con `outbound-ready`; AF-03 lo envía automáticamente desde el correo de EMC. El panel muestra «Enviando…» hasta el resultado.

**Fallos:** si el envío falla definitivamente, el documento sigue `generado` y el ejecutivo recibe la notificación.

### AF-06 Chat (solo FAQ)

**Disparador:** `POST /v1/public/chat`.

1. Límite de tasa: 20 mensajes por IP cada 10 minutos; sesión anónima.
2. **Preguntas frecuentes:** búsqueda de texto completo en español sobre `faq_items`; si supera el umbral, responde con esa respuesta.
3. **Sin coincidencia:** respuesta fija «En este momento no puedo responder, déjanos tus datos y un ejecutivo te contactará».
4. **Dejar datos y WhatsApp:** ofrece `accion_ui = abrir_formulario` («Déjanos tus datos», abre el formulario corto y entra por AF-01) y derivar al WhatsApp del ejecutivo cuando pide una persona.
5. Guarda `conversations` y `chat_messages`; al crearse el lead, vincula la conversación.

**Límites del chat:** solo preguntas frecuentes (sin IA); no crea leads, no bloquea stands, no promete descuentos ni precios y nunca muestra datos de clientes.

### AF-07 Reservar, vender, liberar, venta directa

**Reservar:** el ejecutivo presiona «Reservar stand» (lead con stand bloqueado) o «Reservar para un cliente» (stand disponible). La API verifica propiedad, ejecuta `bloqueado_temporal → reservado` o `disponible → reservado`, pone `hold_expires_at = NULL`, crea `reservations` (`reservado`), lead → Reservado y registra evento, actividad y auditoría, en una transacción; un stand no puede tener dos reservas activas.

**Vender:** valida campos y reserva activa; `reservado → vendido`, `reservations.status = vendido` con `sold_at`; lead → Vendido cuando todos sus stands estén vendidos; actualiza reportes; audita.

**Liberar:** `reservado → disponible` con motivo; la reserva pasa a `cancelado`; lead → Descartado o etapa anterior.

**Venta directa (administrador):** verifica que cada stand esté `disponible` y `enabled`, en orden ascendente de `id` con operación condicional. En una transacción: busca o crea la empresa (duplicados a revisión), crea el lead en Vendido (`carga_admin`) con el ejecutivo elegido, `lead_items`, `reservations` en `vendido` con `sold_at`, pone los stands en Vendido y registra `stand_events` y `audit_log`. Si un stand no está disponible, revierte todo e indica cuál.

### AF-08 Importación

1. [API] Lee el CSV contra la plantilla fija (máx. 5 MB), valida columnas y formatos por fila y genera la vista previa.
2. [API] Normaliza y detecta duplicados contra la base y dentro del archivo.
3. [API] Al confirmar, crea empresas y contactos; `contact_status = sin_contacto` si no hay ningún dato; los duplicados van a `duplicate_candidates`.
4. [API] Asigna: la cartera de un ejecutivo queda a su nombre; la del administrador se reparte (`04` §3) o va al elegido.
5. [API] Entrega resumen y archivo de errores. Las empresas quedan en seguimiento «sin seguimiento» (y entran a AF-04 si procede).

### AF-09 Baja y exclusión

1. «Marcar No contactar» (administrador o ejecutivo) o registro de que el cliente respondió «NO ENVIAR».
2. La API marca la empresa, agrega correo y teléfono (y opcionalmente el dominio) a `suppression_list`, cancela invitaciones y N1 pendientes y audita.
3. Todo envío consulta la lista al reclamarse (AF-03). Quitar a alguien requiere al administrador y queda auditado.

### AF-10 Notificaciones

| Evento | Panel | Correo |
|---|---|---|
| Lead asignado | Sí | Sí |
| Stand bloqueado | Sí | Sí |
| Bloqueo por expirar / expirado | Sí | No |
| Reasignación | Sí | Sí |
| Falla definitiva de un envío | Sí | No |

Los correos internos son `outbound_messages` de tipo `interno`, enviados por AF-03; no cuentan para el tope de invitaciones.

### AF-11 Respaldos

Los respaldos son manuales desde el panel (`03` §3.12): empresas, contactos,
oportunidades, reservas y ventas en Excel. No hay respaldos automáticos.

Fuera de la ventana operativa, cron-job.org consulta `GET /health/automation`
y avisa por correo al administrador si responde error (503). Vigila el scheduler
del backend y la cola de envío.

---

## 3. Workflows de n8n (solo envío de correo)

n8n solo envía el correo: `dispatch_outbound` es su único trabajo esencial. Cada workflow es un JSON versionado en `n8n/workflows/`, con zona horaria `America/La_Paz`.

| Workflow | Disparador | Llamada |
|---|---|---|
| `dispatch_outbound` | Cada minuto en la ventana y webhook `outbound-ready` | `outbound/claim` → SMTP → `outbound/{id}/result` (AF-03) |
| `error_notify` | Error Trigger | `alerts/system` (menor; puede migrarse al backend) |

`tick` y `daily` los ejecuta el scheduler interno del backend (AF-02): la verificación de estados, la liberación de bloqueos, las alertas y el seguimiento funcionan aunque n8n esté caído.

### 3.1 Reglas comunes

1. **Solo HTTP hacia la API** (`/v1/internal`, `04` §6.6); sin acceso a la base de la aplicación ni reglas de negocio.
2. **Ventana operativa** (`automation.window`): lunes a sábado, 08:00–20:00 (La Paz). Fuera de ella no se consulta la base: el plan gratuito de Neon tiene 100 horas de cómputo al mes y suspende la base tras 5 minutos de inactividad.
3. **API dormida:** Render puede tardar hasta un minuto en despertar. Todo nodo HTTP usa timeout de 90 s y 3 intentos con 30 s de pausa. El scheduler del backend ejecuta `tick` cada 5 minutos durante la ventana.
4. **Sin cruces:** las ejecuciones pueden solaparse; la seguridad la dan `FOR UPDATE SKIP LOCKED`, `claim_token` e `idempotency_key`. Tiempo máximo por ejecución: 5 minutos.
5. **Latido:** cada ejecución registra una fila en `automation_runs`; la API vigila con ella el scheduler del backend y la cola de envío.
6. **Purga:** `EXECUTIONS_DATA_PRUNE=true` y `EXECUTIONS_DATA_MAX_AGE=168`.

---

## 4. Estados de los objetos

| Objeto | Estados | Quién cambia |
|---|---|---|
| Stand | `disponible`, `bloqueado_temporal`, `reservado`, `vendido` | Sistema, ejecutivo, administrador (`04` §2) |
| Lead | `nuevo`, `contactado`, `interesado`, `propuesta_enviada`, `negociacion`, `reservado`, `vendido`, `descartado` | Sistema, ejecutivo, administrador |
| Empresa | `prospecto`, `en_gestion`, `cliente`, `descartada` | Administrador y sistema |
| Documento | `generado`, `enviado`, `anulado` | Usuario (anular), sistema (enviado) |
| Mensaje | `en_cola`, `enviando`, `enviado`, `fallido`, `cancelado`, `omitido` | API, según el resultado que informa n8n |
| Plantilla | `borrador`, `activa` (publicada), `archivada` | Administrador |

---

## 5. Criterios de aceptación

| Flujo | Criterio |
|---|---|
| AF-01 | 100 solicitudes simultáneas sobre el mismo stand: 1 bloqueo y 99 respuestas 409, sin datos huérfanos |
| AF-01 (vencido) | Si un cliente toma un stand con bloqueo vencido antes de `tick`, el titular anterior recibe N1 una sola vez |
| AF-01 (orden) | Dos solicitudes cruzadas sobre los mismos 3 stands no se interbloquean |
| AF-01 (formulario) | Con solo empresa, correo, rubro, país y WhatsApp se crea el lead |
| AF-02 | Un bloqueo se lee como Disponible al vencer y el scheduler del backend persiste la liberación aunque n8n esté detenido. Con plantilla N1 publicada y correo válido, N1 se encola una sola vez (plantilla: Fase 3) |
| AF-02 (alertas) | Cada alerta se crea una sola vez por condición, incluso con ejecuciones concurrentes |
| AF-03 | Dos ejecuciones simultáneas de `dispatch_outbound` no envían el mismo mensaje dos veces |
| AF-03 (recuperación) | Con n8n detenido 10 minutos, al volver se envían los pendientes sin duplicar; un webhook perdido no pierde el mensaje |
| AF-03 (seguridad) | `/v1/internal/*` responde 401 sin la clave; la API nunca abre SMTP |
| AF-04 | En modo automático, una empresa nueva con correo recibe una sola invitación; ninguna empresa excluida recibe correo; en modo manual no se envía nada sin acción |
| AF-05 | Un ejecutivo genera y envía un documento de una plantilla publicada sin aprobación; no puede usar una plantilla en borrador |
| AF-05 (correo) | «Enviar por correo» sale por n8n desde el correo de EMC; sin correo registrado el botón no envía |
| AF-05 (bloques) | Editar una cláusula bloqueada → `block_locked`; bloque inexistente → `block_unknown` |
| AF-05 (hoja) | Un cuerpo que no cabe en una hoja → `document_overflow` |
| AF-05 (descuento) | Un ejecutivo no puede superar el tope de descuento |
| AF-06 | El chat responde solo desde las preguntas frecuentes; sin coincidencia responde con el mensaje fijo y ofrece dejar datos o derivar a WhatsApp |
| AF-07 | Un stand no puede tener dos reservas activas |
| AF-07 (venta directa) | Dos ventas directas simultáneas sobre el mismo stand: 1 venta y 1 error, sin registros huérfanos |
| AF-08 | Un CSV con duplicados y filas inválidas no crea duplicados y entrega archivo de errores |
