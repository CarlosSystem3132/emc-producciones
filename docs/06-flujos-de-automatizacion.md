# Flujos de automatización y correo

## Plataforma Comercial EMC Expo El Alto 2027

Versión 1.5 · 16 de diciembre de 2026 · Arquitectura: `02`. API interna: `04` §6.6. Entornos: `08`.

---

## 0. Principios

1. **El backend decide.** Precios, disponibilidad, estados y permisos solo los determina el código. El chat es solo preguntas frecuentes (sin IA).
2. **La API decide; los servicios externos disparan/transportan.** Northflank Cron dispara `tick` y `daily`; n8n envía por SMTP y recoge correo por IMAP. Toda regla vive en la API.
3. **Idempotencia:** cada llamada de n8n y cada paso pueden ejecutarse dos veces sin duplicar efectos (`idempotency_key`, `UNIQUE`, `claim_token`, `dedup_key`).
4. **El seguimiento y los estados no dependen de n8n ni de un proceso web residente:** Northflank Cron llama endpoints internos cada minuto; la API ejecuta las transiciones incluso cuando Render estaba dormido.
5. **Todo queda registrado:** `audit_log`, `stand_events`, `outbound_messages`, `automation_runs`.

## 1. Qué se automatiza y qué no

| Función | Automatización | Decisión |
|---|---|---|
| Envío de correo desde el correo de EMC | n8n (`dispatch_outbound`) | Necesaria: Render Free bloquea el SMTP |
| Liberar bloqueos y negociaciones vencidas, alertas | Northflank Cron llama endpoints internos; la API ejecuta | Necesaria: no depende de n8n ni de Render siempre activo |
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
10. Confirma la transacción, responde 201 con el enlace `wa.me` del ejecutivo o el canal general EMC si no existe candidato elegible, y avisa a n8n con `outbound-ready`.

**Estados:** stand → Bloqueado temporal; lead → Nuevo.
**Fallos:** conflicto → 409 y rollback total; falla del correo → reintentos (AF-03); n8n detenido → los mensajes quedan `en_cola`.

### AF-02 Tareas programadas fiables (`tick` cada minuto y `daily` 08:00)

**Disparador:** dos tareas Cron de Northflank, independientes del proceso web de Render. No se ejecuta un scheduler crítico dentro de FastAPI. Cada llamada usa `X-Internal-Key`, timeout de 90 segundos y reintentos. La API aplica transacciones, bloqueos de fila, idempotencia y auditoría.

**`POST /v1/internal/automation/tick`** (cada minuto, `America/La_Paz`):

| Tarea | Regla |
|---|---|
| Aviso de bloqueo inicial | Cuando reste `hold.warning_minutes` para el vencimiento (10 minutos por defecto; minuto 20 si el bloqueo es de 30), alerta una sola vez al ejecutivo y administrador. |
| Expirar bloqueo inicial | Si `hold_expires_at <= now()` y el stand sigue `bloqueado_temporal`, liberar a `disponible`, limpiar referencias, escribir `stand_events` y `audit_log`, marcar reserva `expirada`, notificar. |
| Aviso de negociación | A `negotiation.warning_minutes` antes de `negotiation_expires_at` (10 minutos por defecto), alertar una sola vez al ejecutivo y administrador. |
| Expirar negociación | Si `negotiation_expires_at <= now()`, reserva `en_negociacion` pasa a `expirada`, stand `reservado` pasa a `disponible`, se registran eventos/auditoría y se notifica. El lead y la empresa permanecen en CRM. |
| Recuperación de cola | Mensajes `enviando` sin resultado tras 10 minutos vuelven a `en_cola` con control de intentos. |
| Salud | Compara antigüedad de cola, estado de cuenta de envío y último latido de tareas; crea alerta de sistema deduplicada. |

**`POST /v1/internal/automation/daily`** (08:00, lunes a sábado): alerta de oportunidad sin actividad por encima de `alerts.inactive_days` (7), limpieza de tokens/enlaces/sesiones y tareas de mantenimiento. No libera ni extiende reservas; eso corresponde a `tick`.

**Configuración obligatoria:** `hold.minutes` (30 por defecto), `hold.warning_minutes` (10 por defecto), `negotiation.minutes` (valor positivo que el administrador debe definir antes de producción) y `negotiation.warning_minutes` (10 por defecto). No se permite iniciar negociación ni crear una reserva directa si `negotiation.minutes` no está configurado.

**Idempotencia y recuperación:** si Cron repite una llamada, cada vencimiento/aviso se procesa una sola vez mediante `FOR UPDATE SKIP LOCKED`, claves de deduplicación y transacción. Si Render está dormido, la llamada lo despierta; Northflank reintenta el arranque lento. Si n8n está detenido, los stands igualmente se liberan; los correos permanecen en cola. El monitor externo vigila el último `automation_run` y alerta cuando no hay latido.

### AF-03 Envío de correo saliente (`dispatch_outbound`)

**Disparador:** cada minuto en la ventana operativa y webhook `outbound-ready`. n8n transporta el correo; la API decide destinatario, elegibilidad, contenido y estado.

1. n8n reclama mensajes mediante `POST /v1/internal/outbound/claim`; la API bloquea filas `en_cola` con `FOR UPDATE SKIP LOCKED`, valida exclusión y topes y entrega un `claim_token`.
2. n8n envía con la credencial SMTP de Hostinger. Todos los mensajes utilizan `From: ventas@expoinmobiliariayconstruccion.com` y `Reply-To: ventas@expoinmobiliariayconstruccion.com`. Nunca se usa el correo público del ejecutivo como Reply-To.
3. La invitación inicial y la confirmación de solicitud son texto plano sin adjuntos. La confirmación incluye enlace firmado temporal a la constancia. Los documentos comerciales enviados expresamente desde el panel pueden llevar el PDF adjunto.
4. n8n informa el resultado a `/v1/internal/outbound/{id}/result`. La API actualiza mensaje/documento/empresa/lead y registra auditoría. Los fallos usan retroceso 5, 15 y 45 minutos; después quedan `fallido` y notifican al ejecutivo y administrador.
5. La API aplica límites diarios, ventanas, exclusión, `do_not_contact` y pausa de cuenta. n8n no decide elegibilidad ni altera registros comerciales.

### AF-03B Ingreso de respuestas (`ingest_inbound`)

**Disparador:** n8n IMAP Trigger o polling periódico del buzón central EMC.

1. n8n obtiene correo nuevo del buzón `ventas@expoinmobiliariayconstruccion.com`, conserva `Message-ID`, `In-Reply-To`, `References`, remitente, destinatario, asunto, texto y adjuntos permitidos.
2. Envía el contenido a `POST /v1/internal/inbound/ingest` con `X-Internal-Key` y clave idempotente por `Message-ID`.
3. La API busca el mensaje saliente original, contacto, empresa y lead. Si la correlación es única, registra actividad de correo entrante, vincula el mensaje y notifica al ejecutivo propietario y al administrador.
4. Si no hay correlación inequívoca, crea elemento `revision` en la bandeja administrativa. No asigna por nombre o coincidencia aproximada sin revisión.
5. Mensajes duplicados se marcan como tales y no generan actividades ni notificaciones repetidas. El cuerpo se sanea y se trata como dato no confiable.

### AF-04 Invitación inicial y reenvíos

La invitación inicial no usa `invitations.mode` ni una espera de 24 horas. Se encola inmediatamente después de confirmar una importación administrativa o aprobar una fila de importación ejecutiva, siempre que la empresa sea nueva, tenga correo válido y no esté en exclusión.

- **Importación del administrador:** al confirmar el CSV, la API crea las filas válidas nuevas, asigna por menor cartera activa / ejecutivo elegido / sin asignar y encola invitación de texto plano para las elegibles.
- **Importación del ejecutivo:** todas las filas quedan pendientes. Solo después de aprobación administrativa se crean las empresas nuevas en la cartera del ejecutivo remitente y se encolan invitaciones.
- **Duplicados:** no se crea una empresa nueva ni se genera invitación. Se conserva el propietario actual.
- **Reenvío:** solo por acción explícita de un usuario autorizado. Se valida exclusión, dirección válida, tope diario, intervalo y auditoría.
- **Contenido:** texto plano, sin adjuntos ni píxel de seguimiento, enlace al sitio y datos del ejecutivo responsable; `From` y `Reply-To` son el buzón central EMC.
- **Resultado:** al confirmarse el envío, `companies.invited_at` se informa. Un fallo no marca a la empresa como invitada.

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

### AF-07 Reserva, inicio de negociación, vencimiento, venta y liberación

**Bloqueo temporal inicial:** el formulario público bloquea atómicamente todos los stands seleccionados durante `hold.minutes` (30 por defecto). Se crea una reserva `bloqueo_temporal` por stand y se fija `initial_hold_expires_at`. Al minuto 20 se alerta al ejecutivo y administrador.

**Iniciar negociación:** antes de que venza el bloqueo, solo el ejecutivo propietario puede pulsar «Iniciar negociación». En una transacción, el stand pasa de `bloqueado_temporal` a `reservado`, se limpia `hold_expires_at`, la reserva pasa a `en_negociacion`, se fija `negotiation_started_at` y `negotiation_expires_at = now() + negotiation.minutes`; el lead pasa a `negociacion`. El valor `negotiation.minutes` debe estar configurado por el administrador antes de producción.

**Aviso y vencimiento:** `tick` cada minuto alerta 10 minutos antes (configurable) y, al vencer, cambia la reserva `en_negociacion` a `expirada`, el stand `reservado` a `disponible`, registra `stand_events`, `audit_log` y actividad de sistema y notifica al ejecutivo y administrador. El lead no se descarta; permanece en CRM y puede continuar seguimiento sin ese stand.

**Extensión:** solo el administrador puede extender la negociación, con motivo obligatorio, nuevo vencimiento y fila en `reservation_extensions`. No se permiten extensiones automáticas ni reinicios indefinidos por el ejecutivo.

**Confirmar reserva:** cuando el cliente confirma formalmente antes del vencimiento, el ejecutivo pulsa «Confirmar reserva». La reserva pasa de `en_negociacion` a `reservado`, se limpia `negotiation_expires_at` y el lead pasa a `reservado`; el stand permanece ocupado hasta venta o cancelación.

**Venta:** desde una reserva confirmada, valida campos y reserva activa; stand `reservado → vendido`, reserva `vendido` con `sold_at`; lead → `vendido` cuando todos sus stands estén vendidos.

**Cancelación/liberación manual:** usuario autorizado con motivo; stand vuelve a `disponible`, reserva pasa a `cancelada`, lead permanece en la etapa correspondiente salvo que el usuario registre explícitamente descarte con motivo.

**Venta directa (administrador):** verifica que cada stand esté disponible y habilitado, crea/reutiliza empresa y lead, crea reserva `vendido`, actualiza stands y registra auditoría en una sola transacción.

### AF-08 Importación CSV y aprobación

1. La API valida el CSV (máx. 5 MB), plantilla fija, columnas y formatos por fila.
2. Normaliza empresas y detecta duplicados contra la base y dentro del archivo. Los duplicados no se fusionan automáticamente.
3. **Carga del administrador:** vista previa; el administrador elige reparto por menor cartera activa, ejecutivo específico o sin asignar; al confirmar se crean empresas nuevas válidas, se guardan resultados por fila y se encolan invitaciones iniciales elegibles.
4. **Carga del ejecutivo:** se almacena el archivo y las filas en `pendiente_aprobacion`. No se crea empresa efectiva, no se asigna cartera y no se envía correo antes de la aprobación.
5. El administrador aprueba o rechaza filas individualmente o en lote. Al aprobar una fila nueva, se crea la empresa en la cartera del ejecutivo remitente y se encola invitación si es elegible. Una fila duplicada conserva la empresa existente y su propietario; nunca dispara invitación duplicada.
6. El sistema registra quién revisó cada fila, fecha, motivo y resultado. Se puede descargar el reporte de errores.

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
| Negociación por vencer / expirada | Sí | No |
| Respuesta de correo entrante | Sí (ejecutivo propietario y administrador) | No (se registra en buzón central) |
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

## 3. Workflows de n8n y tareas Cron

n8n transporta correo saliente y entrante; no ejecuta reglas comerciales. Cada workflow es un JSON versionado en `n8n/workflows/`, con zona horaria `America/La_Paz`. Northflank Cron ejecuta las tareas de negocio llamando a la API.

| Workflow | Disparador | Llamada |
|---|---|---|
| `dispatch_outbound` | Cada minuto en la ventana y webhook `outbound-ready` | Reclama → SMTP central → reporta resultado (AF-03) |
| `ingest_inbound` | IMAP Trigger/polling | Ingesta respuesta al buzón EMC → API correlaciona (AF-03B) |
| `error_notify` | Error Trigger | `alerts/system` |
| Northflank Cron `tick` | Cada minuto | `/v1/internal/automation/tick` |
| Northflank Cron `daily` | 08:00 | `/v1/internal/automation/daily` |

`tick` y `daily` son disparados por Northflank Cron y ejecutados por la API (AF-02): liberación de bloqueos y negociaciones funciona aunque n8n esté caído o Render se haya dormido, porque el cron despierta la API y reintenta.

### 3.1 Reglas comunes

1. **Solo HTTP hacia la API** (`/v1/internal`, `04` §6.6); sin acceso a la base de la aplicación ni reglas de negocio.
2. **Ventana operativa** (`automation.window`): lunes a sábado, 08:00–20:00 (La Paz) para correo. Northflank Cron ejecuta `tick` cada minuto según el horario operativo configurado y procesa vencimientos; la API puede recibir disparos de recuperación tras interrupciones.
3. **API dormida:** Render puede tardar hasta un minuto en despertar. Los cron jobs HTTP usan timeout de 90 s y 3 intentos con 30 s de pausa. El `tick` externo se ejecuta cada minuto.
4. **Sin cruces:** las ejecuciones pueden solaparse; la seguridad la dan `FOR UPDATE SKIP LOCKED`, `claim_token` e `idempotency_key`. Tiempo máximo por ejecución: 5 minutos.
5. **Latido:** cada ejecución de Northflank Cron registra una fila en `automation_runs`; la API vigila el último `tick`, `daily` y la cola de envío.
6. **Purga:** `EXECUTIONS_DATA_PRUNE=true` y `EXECUTIONS_DATA_MAX_AGE=168`.

---

## 4. Estados de los objetos

| Objeto | Estados | Quién cambia |
|---|---|---|
| Stand | `disponible`, `bloqueado_temporal`, `reservado`, `vendido`, `inhabilitado` | Sistema, ejecutivo, administrador (`04` §2) |
| Lead | `nuevo`, `contactado`, `interesado`, `propuesta_enviada`, `negociacion`, `reservado`, `vendido`, `descartado` | Sistema, ejecutivo, administrador |
| Empresa | `prospecto`, `en_gestion`, `cliente`, `descartada` | Administrador y sistema |
| Documento | `generado`, `enviado`, `anulado` | Usuario (anular), sistema (enviado) |
| Reserva | `bloqueo_temporal`, `en_negociacion`, `reservado`, `vendido`, `expirada`, `cancelada` | API y sistema de expiración |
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
| AF-02 | Northflank Cron invoca tick cada minuto; bloqueos iniciales y negociaciones se liberan incluso con n8n detenido y Render dormido. Cada transición y aviso se procesa una sola vez |
| AF-02 (alertas) | Cada alerta se crea una sola vez por condición, incluso con ejecuciones concurrentes |
| AF-03 | Dos ejecuciones simultáneas de `dispatch_outbound` no envían el mismo mensaje dos veces |
| AF-03 (recuperación) | Con n8n detenido 10 minutos, al volver se envían los pendientes sin duplicar; un webhook perdido no pierde el mensaje |
| AF-03 (seguridad) | `/v1/internal/*` responde 401 sin la clave; la API nunca abre SMTP |
| AF-04 | La importación administrativa confirmada o la fila ejecutiva aprobada encola una sola invitación inicial; filas pendientes, duplicadas o excluidas no reciben correo |
| AF-05 | Un ejecutivo genera y envía un documento de una plantilla publicada sin aprobación; no puede usar una plantilla en borrador |
| AF-05 (correo) | «Enviar por correo» sale por n8n desde el buzón central EMC, con Reply-To central; documentos comerciales adjuntan PDF |
| AF-05 (bloques) | Editar una cláusula bloqueada → `block_locked`; bloque inexistente → `block_unknown` |
| AF-05 (hoja) | Un cuerpo que no cabe en una hoja → `document_overflow` |
| AF-05 (descuento) | Un ejecutivo no puede superar el tope de descuento |
| AF-06 | El chat responde solo desde las preguntas frecuentes; sin coincidencia responde con el mensaje fijo y ofrece dejar datos o derivar a WhatsApp |
| AF-07 | Un stand no puede tener dos reservas activas |
| AF-07 (venta directa) | Dos ventas directas simultáneas sobre el mismo stand: 1 venta y 1 error, sin registros huérfanos |
| AF-08 | Un CSV con duplicados y filas inválidas no crea duplicados y entrega archivo de errores |


| AF-03B | Respuesta a un correo EMC se correlaciona con empresa/lead y notifica al ejecutivo; mensaje no correlacionado queda en revisión administrativa |
| AF-07 (negociación) | Iniciar negociación detiene el plazo inicial y fija el plazo configurado; aviso 10 minutos antes; al vencer se libera el stand y el lead permanece en CRM |
| AF-07 (confirmación) | Confirmar reserva antes del vencimiento cambia `en_negociacion` a `reservado`, elimina el plazo y mantiene el stand ocupado |
| AF-07 (extensión) | Ejecutivo no puede extender; administrador puede hacerlo con motivo y auditoría |
| AF-08 (ejecutivo) | CSV de ejecutivo no crea empresas ni envía invitaciones hasta aprobación; aprobar filas nuevas las incorpora a su cartera |
| AF-08 (admin) | CSV administrativo permite reparto equitativo, ejecutivo específico o sin asignar |
| AF-13 | `From` y `Reply-To` de todos los mensajes son el buzón EMC central; no se usa correo personal del ejecutivo |
