# Historial de cambios — documentación EMC v1.5

**Fecha:** 16 de diciembre de 2026
**Base:** paquete documental v1.4 entregado por el propietario
**Estado:** documentación funcional y técnica consolidada; pendiente de implementación y pruebas de aceptación en código.

## 1. Cambios principales

- Eliminada la contradicción que excluía la liberación automática de reservas. Se especifican el bloqueo inicial, aviso previo, inicio de negociación, vencimiento y liberación automática.
- Incorporado el plazo de negociación configurable por el administrador, aviso 10 minutos antes y extensión solo administrativa con motivo y auditoría.
- Diferenciadas las reservas `bloqueo_temporal`, `en_negociacion`, `reservado`, `vendido`, `expirada` y `cancelada`. Una reserva formalmente confirmada por el cliente deja de vencer por el temporizador de negociación.
- Cambiada la asignación automática: menor cantidad de empresas activas en cartera, no menor cantidad de leads; desempate rotativo y persistencia del propietario existente.
- Incorporada la aprobación administrativa de importaciones CSV presentadas por ejecutivos, con aprobación/rechazo individual o masivo.
- Definidos los tres modos de importación administrativa: reparto equitativo, ejecutivo específico o sin asignar.
- Cambiada la invitación inicial: se encola tras importación administrativa confirmada o aprobación de filas ejecutivas; texto plano, sin adjuntos; eliminada la espera global de 24 horas y el modo automático/manual anterior.
- Centralizados `From` y `Reply-To` en `ventas@expoinmobiliariayconstruccion.com`. Añadido el flujo IMAP entrante, correlación por cabeceras y bandeja administrativa para mensajes ambiguos.
- Reemplazado el scheduler residente en FastAPI/Render por dos Cron Jobs de Northflank: `tick` cada minuto y `daily` a las 08:00.
- Actualizada la constancia con empresa, stand, paquete, precio aplicado, moneda, ejecutivo y vencimiento. El correo de confirmación usa enlace firmado temporal y no adjunta el PDF.
- Alineados paneles, API, modelo de datos, flujos por rol, automatizaciones, despliegue, plan por fases, guía de implementación y reglas de agentes.

## 2. Archivos actualizados

`README.md`, `AGENTS.md`, `docs/01` a `docs/11`; se incorpora `docs/12-decisiones-y-aceptacion.md` y este historial.

## 3. Recursos preservados

Se preservan sin modificación los layouts, fuentes, logo, CSS y plantillas Jinja2 que venían en `templates/layouts/expoinco/`. No se rediseñó el sitio público ni se alteraron datos originales del catálogo.

El ZIP recibido no contenía el directorio `design/` aunque algunos documentos anteriores lo citaban. `docs/07` deja constancia de esa ausencia y no afirma que las pruebas visuales históricas hayan sido repetidas en esta entrega.

## 4. Alcance de esta entrega

Esta entrega modifica únicamente documentación. No genera migraciones Alembic, endpoints, workflows JSON, credenciales, cron jobs desplegados ni cambios en el repositorio de código. Esos artefactos deberán implementarse siguiendo esta línea base y validarse con los escenarios `EMC-001` a `EMC-019` de `docs/12`.

## 5. Validación del código — Fase 0 (16 de diciembre de 2026)

Primera entrega de alineación del código con la línea base documental. El estado
real verificado y las desviaciones se registran en `docs/14`.

- **Eliminado el scheduler residente** del proceso web (`internal/scheduler.py` y
  su arranque en `main.py`), conforme a `AGENTS.md` regla 4, `docs/12` DEC-12 y
  `docs/10` §9. `tick` y `daily` solo se ejecutan cuando Northflank Cron llama a
  los endpoints internos. Eliminada la variable `SCHEDULER_ENABLED`, que no
  figuraba en `docs/08` §5, de `config.py`, `render.yaml`, `docker-compose.yml` y
  `.env.example`.
- **Alineadas las rutas internas** con `docs/04` §6.5 y `docs/08` §11.1:
  `/v1/internal/automation/tick` y `/v1/internal/automation/daily`.
- **Corregidos comentarios y docstrings** que describían el comportamiento
  prohibido, la referencia inexistente `docs/09 §18` y la atribución del latido de
  `automation_runs` a n8n en vez de a los disparadores de la automatización.
- **Actualizada la documentación al estado real:** `docs/02` §1.4 (árbol y tabla de
  módulos), `docs/11` §7.2 (variables de entorno) y nuevo `docs/14`.
- **Unificada la versión** de la aplicación (`0.2.0`) en `main.py` y
  `pyproject.toml`.
- **Corregidos dos defectos de ejecución** detectados en la revisión:
  `register_company_candidates` se llamaba con argumentos ajenos a su firma
  (provocaba `TypeError` en la solicitud pública con coincidencias de duplicado) y
  `outbound/invitations.py` anotaba un tipo inexistente (`docs/14` §5.1).

Quedan pendientes, por fase, las desviaciones abiertas de `docs/14` §5: contrato y
vencimiento de negociación (Fase 1), aviso de bloqueo configurable (Fase 2),
correo entrante `/v1/internal/inbound/ingest` (Fase 3) y observabilidad (Fase 5).

## 6. Validación del código — Fase 1, núcleo comercial (16 de diciembre de 2026)

Alineación de la máquina de estados de la reserva con `docs/04` §1.3, §2 y §4.2 y
con `docs/06` AF-07. Detalle completo en `docs/14` §5.

- **Estados de reserva documentados:** `bloqueo_temporal`, `en_negociacion`,
  `reservado`, `vendido`, `expirada`, `cancelada` (migración `0012`). El valor
  legado `cancelado` se corrige a `cancelada`. El índice único parcial de reservas
  activas cubre los cuatro estados activos; `expirada` y `cancelada` no lo ocupan.
- **Plazos excluyentes:** `initial_hold_expires_at` (bloqueo web) y
  `negotiation_expires_at` (negociación), con `negotiation_started_at`, `expired_at`
  y `cancelled_at`, más la tabla `reservation_extensions` (`docs/12` DEC-08).
- **Flujo completo:** el formulario público crea la reserva `bloqueo_temporal`;
  «Iniciar negociación» la pasa a `en_negociacion` con el plazo configurado;
  «Confirmar reserva» la deja `reservado` y detiene el temporizador; la venta se
  registra desde una reserva confirmada; el vencimiento libera el stand, marca la
  reserva `expirada` y conserva lead y empresa en CRM (EMC-007 a EMC-009, EMC-020).
- **Extensión del plazo:** solo administrador, con motivo, vencimiento anterior y
  nuevo, fila en `reservation_extensions` y auditoría (EMC-017, EMC-018).
- **`negotiation.minutes` obligatorio:** sin la configuración del administrador la
  API rechaza iniciar negociación y reservar (`docs/12` DEC-01, `docs/08` §11.3).
- **`tick` cumple el contrato** de `docs/04` §6.5:
  `{initial_holds_released, negotiations_expired, warnings_created, requeued, health}`,
  y procesa el vencimiento de negociación cada minuto. Los avisos usan
  `hold.warning_minutes` y `negotiation.warning_minutes` (10 por defecto) en vez de
  un minuto absoluto fijo.
- **Liberación sin descarte automático:** el lead permanece en su etapa salvo que el
  usuario registre explícitamente un descarte con motivo (`docs/06` AF-07).
- **Corregida la documentación** de `docs/04` §7.5 y `docs/06` §4, que listaban los
  estados de reserva sin `reservado` (`docs/14` §7.1).

Pendiente en Fase 1: `change-stand` y `add-stand` (`docs/04` §6.3/§6.4) y la
aprobación de importaciones de ejecutivos (`docs/12` DEC-05).

## 7. Validación del código — Fase 1, gestión de stands de la oportunidad (17 de diciembre de 2026)

«Cambiar stand» y «Agregar stand» con las decisiones del propietario, y `items` en
las respuestas de oportunidades (`docs/04` §6.4).

- **`POST /leads/{id}/change-stand`** (admin y ejecutivo): el nuevo stand queda
  **Reservado** y el anterior **Disponible**; el paquete se mantiene o se cambia
  según indique el ejecutivo (omitir `package_id` lo conserva, `null` deja los
  beneficios básicos). No se cambia un stand vendido y las acciones solo aplican a
  oportunidades abiertas. El precio se recalcula con el nuevo stand y el paquete
  elegido (`docs/04` §1.8) y, si el ejecutivo no informa descuento, se conserva el
  ya aprobado para la línea.
- **`POST /leads/{id}/add-stand`**: un stand **disponible** queda **Reservado** y
  entra en la negociación en curso **con el mismo vencimiento**, sin reiniciar el
  plazo (`docs/04` §4.2). Sin negociación vigente se abre una con
  `negotiation.minutes` (`docs/04` §2).
- **`items`** en `GET /leads` y `GET /leads/{id}`: `stand_id`, `stand_code`,
  `stand_status`, `stand_hold_expires_at`, `package_id`, `package_name` y precios
  con su instantáneo, consultados en una sola sentencia por página.
- **Pruebas:** `tests/test_fase1_stands_oportunidad.py` (6 casos): conservación del
  plazo al cambiar y al agregar, cambio/mantenimiento de paquete, exigencia de
  stand disponible, rechazo tras la venta y en oportunidades cerradas.

Pendiente en Fase 1: aprobación de importaciones de ejecutivos (`docs/12` DEC-05,
`docs/14` DEV-19 y DEV-21).

## 8. Validación del código — Fase 1, importaciones con aprobación (17 de diciembre de 2026)

Cierre de la Fase 1 (`docs/09` §1): se completa la aprobación administrativa de
las importaciones de ejecutivos (DEV-19 y DEV-21, `docs/12` DEC-05) y se ajustan
dos reglas de la importación. Detalle de desviaciones en `docs/14` §5.

- **Superficie de importación idéntica a `docs/04` §6.3 y §6.4:** en
  `/v1/admin`, `GET /imports/pending`, `POST /imports/{id}/confirm` (solo carga
  administrativa), `POST /imports/{id}/rows/{row_id}/approve|reject` y
  `POST /imports/{id}/approve-batch|reject-batch`; en `/v1/exec`,
  `POST /imports/{id}/submit`, que deja la carga en `pendiente_aprobacion` sin
  crear cartera ni enviar correo (EMC-002). La presentación es idempotente.
- **Columnas de revisión** (`docs/04` §1.3, migración `0013`): en `imports`,
  `submitted_by_exec_id`, `reviewed_by`, `reviewed_at` y `assignment_mode`; en
  `import_rows`, `approved_at` y `rejection_reason`. Estados de la importación
  `procesando`, `pendiente_aprobacion`, `aprobada`, `rechazada` y `parcial`, y
  resultado por fila `pendiente`, `aprobada`, `rechazada`, `duplicada` y `error`.
- **Aprobación por fila y por lote:** la aprobación crea solo las filas nuevas en
  la cartera del ejecutivo remitente y encola la invitación inicial si es
  elegible (EMC-003); las filas duplicadas conservan la empresa existente y su
  propietario, sin segunda empresa ni invitación (EMC-004); el rechazo conserva
  la fila y el motivo. Una decisión ya tomada no se vuelve a aplicar.
- **`confirm` es solo para cargas del administrador** (`docs/04` §6.3): una
  importación de ejecutivo, presentada o en borrador, responde
  `not_admin_import`. Su cartera solo se incorpora mediante la revisión de
  filas, de modo que las empresas aprobadas siempre quedan a nombre del
  remitente y nunca se reasignan por confirmación directa.
- **«Sin contacto» en importaciones** (`docs/03` §3.2): una fila sin correo,
  WhatsApp ni teléfono crea la empresa como `sin_contacto`, aunque traiga el
  nombre del contacto.
- **Pruebas:** `tests/test_fase1_aprobacion_importaciones.py` (11 funciones) y
  `tests/test_fase1_empresas_importacion.py` (9 funciones) cubren EMC-002,
  EMC-003 y EMC-004, más los tres modos de asignación administrativa
  (`docs/12` §4) y las reglas de duplicados. La suite completa queda en verde.
- **Calidad:** `ruff` en verde y `mypy` sin errores en el código y las pruebas
  de las fases 0 y 1; los errores restantes pertenecen a los módulos y pruebas
  de las fases 2 a 5 (`docs/14` §5.2).

## 9. Validación del código — Fase 2, sitio, panel y automatización (17 de diciembre de 2026)

Cierre de la Fase 2 (`docs/09` §1) a nivel de código: solicitud pública, panel del ejecutivo, tareas programadas y transporte de correo verificados por la suite funcional. Se corrige un defecto de ejecución que impedía encolar el correo N1.

- **Defecto INC-04 (corregido):** `stands/service.py` encolaba el correo N1
  construyendo `OutboundMessage` directamente, sin `from_address` ni `reply_to`.
  La columna es `NOT NULL` (`docs/04` §1.4) y todo envío fija el buzón central EMC
  como `From` y `Reply-To` (`AGENTS.md` regla 4, `docs/12` DEC-07): en ejecución,
  cada liberación de bloqueo con plantilla publicada fallaba al insertar el
  mensaje. El encargo delega ahora en `outbound_service.enqueue`, única vía de
  creación de mensajes (fija el buzón central y deduplica por `idempotency_key`).
- **Semilla de prueba:** la fila de mensaje directa de
  `test_fase1_empresas_importacion.py` completa `from_address`/`reply_to`, como
  todo mensaje real (patrón de `test_fase3_correo_entrante.py`).
- **AF-02 y AF-03 verificados por pruebas:** `test_fase2_automatizacion.py` (10
  funciones) cubre el contrato de `tick`, el reclamo idempotente de la cola y la
  recuperación; `test_fase2_cierre_brechas.py` (14 funciones) cubre exclusión por
  teléfono, freno de la cuenta de envío, avisos al ejecutivo y al administrador,
  salud del `tick`, notificaciones, tablero, inicio del ejecutivo,
  `health/automation`, recuperación de contraseña y rubros;
  `test_fase2_solicitud_publica.py` (2 funciones) cubre la solicitud con stand y
  ejecutivo asignado y la idempotencia.
- **Calidad:** `ruff` en verde. `mypy` sin errores en los módulos de la Fase 2
  (`notifications`, `dashboard`, `outbound`): se corrigieron los tres errores de
  `dashboard/service.py` (conversión segura de `Decimal` y anotación del
  diccionario de tarjetas). Los 12 errores restantes pertenecen a `files`,
  `faq`, `chat`, `reports` y sus pruebas (fases posteriores) y se cierran con su
  fase.
- **Suite completa:** 184 funciones que producen **194 casos, todos en verde**
  (PostgreSQL 16.16).
- **Pendiente operativo (propietario):** la comprobación de correo real en
  Mailpit y de los Cron Jobs de Northflank corresponde a la verificación de
  entorno (`docs/08` §9) y no se ejecuta desde el código.

## 10. Validación del código — Fase 3, documentos, invitaciones y correo entrante (17 de diciembre de 2026)

Cierre de la Fase 3 (`docs/09` §1) a nivel de código: se completa el transporte
de correo entrante (DEV-04) y se retiran los residuos de las claves eliminadas
en v1.5 (DEV-17).

- **DEV-04 (corregido):** la superficie de `docs/04` §6.5 ya existía
  (`POST /v1/internal/inbound/ingest` con correlación, bandeja administrativa
  `GET /inbound`, `GET /inbound/{id}` y `POST /inbound/{id}/resolve`); faltaba el
  workflow de n8n que transporta el buzón. Se crea `n8n/workflows/ingest_inbound.json`
  (IMAP Trigger → normalización del mensaje → `POST /v1/internal/inbound/ingest`
  con `X-Internal-Key`, reintentos y timeout 90 s) y `n8n/README.md` documenta los
  tres workflows (`dispatch_outbound`, `ingest_inbound`, `error_notify`). Sin
  reglas de negocio en n8n ni credenciales en el repositorio (`docs/08` §4,
  §11.2).
- **DEV-17 (corregido):** `scripts/seed_local.py` ya no siembra las claves
  eliminadas `invitations.mode` ni `invitations.wait_hours` (DEC-10). En el
  panel, la pestaña «Invitaciones» deja de leer y guardar esas claves (la API las
  rechaza con `unknown_key`, lo que impedía cargar la sección «Envíos») y su
  texto refleja la regla v1.5: la invitación inicial se encola al confirmar una
  importación administrativa o aprobar filas ejecutivas; el reenvío es solo una
  acción explícita autorizada.
- **Pestaña «Respuestas entrantes» (`docs/03` §3.8):** el panel «Envíos» añade la
  bandeja de respuestas del buzón central: remitente, asunto, empresa, ejecutivo
  asignado, fecha, estado de correlación y transcripción; «Resolver» realiza la
  correlación manual (`EMC-013`) indicando empresa y oportunidad, y «Abrir
  empresa» abre la ventana flotante de la empresa.
- **Pruebas:** `test_fase3_correo_entrante.py` (10 funciones: AF-03B,
  correlación, duplicados y revisión) y `test_fase3_invitaciones.py` (8 funciones,
  incluida la eliminación de las claves DEC-10) en verde; la suite completa se
  ejecuta en la misma entrega.
- **Pendiente operativo (propietario):** probar la respuesta real a un correo
  EMC con el IMAP de Hostinger (`docs/08` §11.2–§11.3) y verificar el build de
  Astro en su entorno (`npm install`/`npm run build` no se ejecutan desde aquí
  por decisión del propietario).

## 11. Validación del código — Fase 4, chat solo FAQ (19 de diciembre de 2026)

Cierre de la Fase 4 (`docs/09` §1) a nivel de código: el chat público responde
solo desde las preguntas frecuentes y el panel «Chat y FAQ» queda verificado
frente a `docs/03` §1.4 y §3.10, `docs/04` §1.5, §6.1, §6.3 y §7 y AF-06.

- **Chat público (AF-06):** `POST /v1/public/chat` busca en `faq_items` con
  texto completo en español (`ts_rank_cd`; la palabra clave marcada por el
  administrador gana como sinónimo) y, sin coincidencia, responde con
  `chat.config.mensaje_sin_ia` y ofrece «Déjanos tus datos»
  (`accion_ui = abrir_formulario`) y la derivación al WhatsApp del ejecutivo.
  Límite de 20 mensajes por IP cada 10 minutos y máximo de caracteres
  configurables (`chat.config.limites`). La conversación se vincula al lead
  cuando el visitante envía el formulario con `conversation_id` (AF-06) o cuando
  el administrador usa «Convertir en lead» (`docs/03` §3.10).
- **Sin IA:** la configuración del chat solo expone `limites` y `mensaje_sin_ia`
  (`extra=forbid`); no hay rutas de proveedores, prompts ni persistencia de
  instrucciones (`docs/01` §3, DEC-03). La sección «Agentes IA» sigue siendo el
  prototipo visual de §3.14, sin backend.
- **Panel «Chat y FAQ» (§3.10):** pestañas «Preguntas frecuentes» (CRUD con
  «Nueva», «Editar» y «Probar»), «Conversaciones» (fecha, intención, estado,
  transcripción y «Convertir en lead») y «Configuración» (mensaje de respaldo y
  límites del chat).
- **DEV-24 (corregido):** `faq/service.py` documentaba que una consulta sin
  coincidencia «pasa al agente de IA»; el chat responde con el mensaje de
  respaldo configurado y no existe agente. Los comentarios quedan alineados con
  `docs/01` §3 y DEC-03.
- **Tipado (`mypy` estricto):** cerrados los 8 errores de la fase —`SPANISH` y
  `RANK_NORMALIZED` anotados como `ColumnElement[str]`, `_message_counts` sin
  acceso a `dict.get` con clave opcional, `purge_old_sessions` alineado con
  `purge_expired_tokens` (`DELETE … RETURNING` en lugar de `Result.rowcount`) y
  comprobación de `None` en las aserciones de `tests/test_fase4_chat.py`.
  Quedan 4 errores de `files` y de la Fase 5 (`docs/14` §5.2).
- **Interfaz:** el botón del widget se etiqueta «Déjanos tus datos», como nombra
  `docs/03` §1.4; sin cambios de estructura ni de estilo del sitio.
- **Pruebas:** `tests/test_fase4_chat.py` (12 funciones) en verde: FAQ CRUD y
  permisos, búsqueda por texto completo y palabra clave, respuesta solo desde
  FAQ, mensaje de respaldo, ausencia de IA, límite por IP, longitud de mensaje,
  configuración del chat, conversaciones y «Convertir en lead», vínculo de la
  conversación con el lead y solicitud sin stands. La limpieza de sesiones
  antiguas (`purge_old_sessions`, tarea `daily`) está cubierta por
  `tests/test_internal.py`. La suite completa se ejecuta en la misma entrega.
- **Pendiente operativo (propietario):** el build de Astro y la revisión visual
  del widget en el sitio real se verifican en su entorno (`docs/08` §9).

## 12. Validación del código — Fase 5, reportes y endurecimiento (19 de diciembre de 2026)

Cierre de la Fase 5 (`docs/09` §1) a nivel de código: observabilidad conectada
y `mypy` estricto en cero (DEV-13 y DEV-14, `docs/14` §5).

- **DEV-13 (corregido):** nuevo `app/core/observability.py`. Los logs de la
  aplicación y de las librerías (Uvicorn, SQLAlchemy) se emiten en JSON con
  `structlog` (`docs/09`), una línea por evento con nivel, marca de tiempo y
  contexto. Sentry se habilita únicamente con `SENTRY_DSN` (`docs/08` §5), que
  ahora se lee en `core/config.py`; sin esa variable no se inicializa cliente y
  la API no envía telemetría a servicios externos. La recolección de cada evento
  se limita a lo imprescindible: sin datos personales, cabeceras, cookies,
  cuerpos de petición, parámetros de URL, datos de consultas ni variables de las
  pilas de llamadas. `create_app` configura ambos al arrancar y registra
  `api_iniciada` con la versión de la aplicación.
- **DEV-14 (cerrado):** `mypy` estricto sin errores. `files/service.py` devuelve
  `presigned_url` con `cast(str, …)` (boto3 sin marcadores de tipos, `docs/10`
  §5); `reports/service.py` anota `_lead_stmt` y `_sales_stmt` con los tipos
  variádicos de `Select` de SQLAlchemy 2.1; `tests/test_fase5_respaldo.py` anota
  `list[list[Any]]`.
- **Pruebas:** `tests/test_fase5_observabilidad.py` (3 funciones) cubre la
  lectura de `SENTRY_DSN`, la no activación de Sentry sin DSN y los logs JSON de
  aplicación y librería. Suite completa: **197 casos en verde**; `ruff` y `mypy`
  en verde.
- **Resto de entregables de la Fase 5** (`docs/09` §1): dashboards, reportes con
  exportación CSV, tarea `daily`, lista de seguridad y respaldo manual ya
  implementados y cubiertos por las pruebas de las fases anteriores. La prueba
  de carga (k6 o Locust, `docs/08` §8) y la comprobación de la lista de
  `docs/08` §9 son verificaciones de entorno del propietario.
- **Auditorías estáticas:** `tools/audit` se ejecutó sobre `backend/` y
  `frontend/`; el detalle y la interpretación de sus falsos positivos quedan en
  `docs/informes/` (`docs/11` §2). Sus hallazgos reales se corrigieron: se
  retiraron `internal/service.last_run_at` (sin uso; la deduplicación de `daily`
  se resuelve con `dedup_key`, AF-02) y `assignment/schemas.assignment_out`
  (serializador sin consumidor), y se documentó `templates/models.Layout`, que
  mapea la tabla `layouts` de `docs/04` §1.4 y debe permanecer en el metadata de
  Alembic. `docs/02` §1.4 refleja que `assignment` ya no lleva `schemas.py`.
- **Pendiente operativo (propietario):** definir el `SENTRY_DSN` del plan Free y
  cerrar la lista de verificación de `docs/08` §9 antes de producción.

## 13. Correcciones de interfaz por rol — negociación, venta e importaciones (19 de diciembre de 2026)

Corrección de los fallos detectados al verificar los flujos de `docs/05`
(`docs/informes/2026-12-19-verificacion-funcionalidades-por-rol.md`). Solo se
modificó `frontend/`: la lógica del backend ya estaba implementada y probada.

- **DEV-25 (corregido) — ciclo de negociación y venta** (AF-07, EMC-007/017/018/020):
  la ventana de la reserva («Reservas y ventas», `docs/03` §3.5 y §6.1) expone
  ahora «Iniciar negociación» (reserva en bloqueo inicial), «Confirmar reserva»
  (negociación en curso) y «Extender negociación» (solo administrador, con motivo
  y nuevo vencimiento auditado). Muestra el inicio de la negociación, el
  vencimiento y el tiempo restante. «Registrar venta» sigue exigiendo la reserva
  confirmada (`docs/04` §2), estado que ahora sí se alcanza desde el panel, y
  «Liberar» aplica al bloqueo, la negociación y la reserva confirmada. Antes de
  esta corrección ninguna acción del panel dejaba la reserva en `reservado`, por
  lo que no podía cerrarse ninguna venta del flujo normal.
- **DEV-26 (corregido) — estados de reserva:** etiquetas con los seis estados de
  `docs/04` §1.3 y §7.5 (`RESERVATION_STATUS_LABELS` en `lib/format.ts`). Se
  comparaba `cancelado` frente al valor real `cancelada`, y `expirada`,
  `en_negociacion` y `bloqueo_temporal` se mostraban como «Reservado».
- **DEV-27 (corregido) — importación del ejecutivo** (DEC-05, EMC-002): el
  asistente llamaba `POST /imports/{id}/confirm`, inexistente en `/v1/exec`.
  Ahora presenta la carga con `POST /imports/{id}/submit`, muestra el estado
  `pendiente_aprobacion` y recuerda que no se crean empresas ni se envían
  invitaciones hasta la aprobación administrativa.
- **DEV-28 (corregido) — importación del administrador** (DEC-11): la
  confirmación enviaba un cuerpo sin `assignment_mode` (la API lo rechazaba con
  422) y el selector no ofrecía «Dejar sin asignar». Ahora envía
  `equitativa`, `ejecutivo_especifico` o `sin_asignar` según el selector.
- **Pendiente (DEV-29):** bandeja de aprobación de las importaciones del
  ejecutivo (`docs/03` §3.2.1: `GET /imports/pending`, aprobación y rechazo por
  fila y en lote). Mientras no exista, la revisión solo es posible por API.
- **Verificación:** los archivos modificados pasaron análisis de sintaxis
  (esbuild) sin errores; la suite completa del backend se ejecuta en la misma
  entrega (**197 casos en verde**), con `ruff` y `mypy` sin cambios. El build de
  Astro y la revisión visual siguen pendientes del entorno del propietario
  (`docs/08` §9).

## 14. Bandeja de aprobación de importaciones — DEV-29 (19 de diciembre de 2026)

Cierre del último hueco del flujo de cartera (`docs/03` §3.2.1, `docs/12`
DEC-05, EMC-003 y EMC-004).

- **Bandeja del administrador:** «Empresas» → «Importaciones pendientes» abre la
  bandeja con el archivo, el ejecutivo remitente, el estado y el resumen de
  filas (válidas, posibles duplicados y con error) de cada carga presentada.
- **Revisión por fila y en lote:** cada fila se muestra con su contenido
  original (razón social, país, contacto), su resultado y el posible duplicado
  que la afecta («Abrir empresa» abre la ficha de la empresa coincidente). Se
  puede aprobar o rechazar fila a fila, con motivo de rechazo, o seleccionar
  varias y aplicar la decisión en lote (`rows/{id}/approve|reject` y
  `approve-batch|reject-batch`). Al aprobar se crean solo las empresas nuevas en
  la cartera del ejecutivo remitente y se encola la invitación inicial si es
  elegible; las filas duplicadas conservan la empresa existente y no disparan
  invitación; el rechazo conserva la fila y el motivo.
- **API:** `row_out` (`imports/schemas.py`) expone ahora `raw`, el contenido
  original de la fila, sin el cual la revisión documentada no era posible. Es el
  único cambio de backend de esta entrega y es aditivo.
- **Prueba:** `test_bandeja_de_revision_expone_la_fila_original` comprueba la
  bandeja con el remitente, la ficha con `raw` y el resultado de la decisión.
  Suite completa: **198 casos en verde**; `ruff` y `mypy` sin errores.
- **Contradicción documental pendiente de decisión:** `docs/03` §3.2.1 pide
  mostrar la «fecha» de la carga, pero `docs/04` §1.3 define `imports` sin
  columna de fecha (solo `reviewed_at`). La bandeja muestra la fecha de revisión
  cuando existe; añadir `created_at` exige una migración y una actualización de
  `docs/04` §1.3, por lo que se deja a decisión del propietario.
- **Pendiente operativo (propietario):** build de Astro y revisión visual de la
  bandeja en su entorno (`docs/08` §9).

## 15. Correcciones finales del plan de verificación (19 de diciembre de 2026)

Cierre de los hallazgos restantes del informe de funcionalidades por rol y de la
única decisión pendiente, resuelta con la recomendación técnica.

- **E-06 (corregido) — indicadores:** «Ocupación» se calcula sobre los stands
  (`reservado` + `vendido` sobre 52, como la meta de `docs/01`) y no sumando
  ventas con reservas confirmadas, que excluía las negociaciones en curso; el
  estado `reservado` del stand las incluye (`docs/04` §7.5). «Reservados» cuenta
  stands en ese estado y «Reservas» del ejecutivo cuenta las activas (bloqueo,
  negociación y confirmada).
- **H-02 (corregido) — «Reasignar oportunidad»:** la ventana de la oportunidad
  ofrece reasignar a un ejecutivo (`POST /leads/{id}/reassign`, solo
  administrador, `docs/03` §3.2), además de la reasignación masiva de empresas y
  de cartera que ya existía.
- **H-03 (corregido) — «Línea de tiempo»:** la ventana de la oportunidad lista
  las actividades registradas con tipo, fecha, resumen y próxima acción
  (`docs/03` §3.2). La ruta `GET /leads/{id}/activities` quedó disponible también
  bajo `/v1/admin`, como pide `docs/04` §6.3 («mismas acciones» que el ejecutivo).
- **H-04/05/06 (corregidos) — documentación (`docs/04` §6):** se documentan
  `GET /v1/public/rubros`, `GET/PUT /v1/admin/chat/config`,
  `GET /v1/exec/reservations` y `GET /leads/{id}/activities`; «CRUD /stands|/zones»
  se precisa como crear/leer/editar (la baja del stand es «Inhabilitar» y no hay
  `DELETE`); y se aclara que «Cambiar contraseña» es `POST /v1/auth/password/change`
  y no una ruta propia de `/v1/exec`.
- **Decisión aplicada (recomendación) — fecha de la carga:** se añadió
  `imports.created_at` (migración `0017`) para que la bandeja de `docs/03` §3.2.1
  muestre la «fecha» de cada carga. Es la lectura coherente de `docs/04` §1.1
  (`created_at` en todas las tablas salvo indicación) frente a la tabla §1.3, que
  no la listaba; §1.3 quedó actualizado. Las filas existentes reciben la fecha de
  la migración.
- **Duplicación terminada:** los catálogos de formularios viven ahora en
  `lib/format.ts` (`LEAD_STAGE_OPTIONS`, `LEAD_STAGE_RELEASE_OPTIONS` y
  `ACTIVITY_TYPE_OPTIONS`/`ACTIVITY_TYPE_LABELS`), en lugar de escribirse a mano
  en cada formulario; era la única duplicación detectada por las auditorías.
- **Verificación:** suite completa en verde, `ruff` y `mypy` sin errores y
  sintaxis de los archivos de interfaz sin errores (esbuild). El build de Astro y
  la revisión visual siguen pendientes del entorno del propietario (`docs/08` §9).

## 16. Guía de arranque desde cero (19 de diciembre de 2026)

Nuevo `docs/15-guia-de-arranque-desde-cero.md`: guía operativa para levantar el
proyecto en una computadora limpia y desplegarlo completo. Cubre, con comandos
reales del repositorio y con los pasos de cada pantalla externa (entrar,
seleccionar, copiar): requisitos, `.env` y generación de claves, Docker Compose,
migraciones de Alembic, semilla local, frontend, configuración de n8n local
(credenciales SMTP/IMAP/Header Auth e importación de workflows), pruebas y
calidad; y en producción: GitHub, Neon (cadena de conexión), Render (servicio
Docker y variables), Northflank (base y servicio de n8n, credenciales y los dos
Cron Jobs `tick`/`daily` con su comando), Hostinger (DNS, build de Astro, cuenta
de correo y verificación SPF/DKIM/DMARC), Cloudflare R2 y Turnstile, Sentry y la
vigilancia de `/health/automation`; más la configuración inicial del panel y el
checklist de `docs/08` §9. El índice de `README.md` quedó actualizado.

## 17. Funcionalidades por rol en lenguaje llano (19 de diciembre de 2026)

Nuevo `docs/16-funcionalidades-por-rol.md`: documento de presentación para
quien no tiene formación técnica. Describe, para el **visitante de la web**, el
**ejecutivo de ventas** y el **administrador**, qué puede hacer cada uno paso a
paso («hace esto → el sistema responde con esto») y **para qué sirve** cada
función, sin términos de programación. Incluye un resumen de permisos por rol y
las notas de valor para la dirección (registro de cada movimiento, avisos antes
de vencimientos, cero doble reserva, documentos con precios congelados y la
aclaración de que la sección «Agentes IA» es una demostración sin inteligencia
artificial conectada). El índice de `README.md` quedó actualizado.

Además se generó **`docs/16-funcionalidades-por-rol.pdf`** (18 páginas), la
versión de presentación de esa guía: portada con la marca, índice, sección por
rol con recorrido paso a paso en tarjetas («USTED hace → EL SISTEMA responde»),
tablas de «para qué sirve cada función», tabla de permisos, garantías, preguntas
frecuentes y glosario. Usa la tipografía de la marca (Montserrat y Fira Sans de
`templates/layouts/expoinco/fonts/`) y la paleta de `docs/07`, sin tocar los
layouts EXPOINCO (que siguen reservados a los documentos comerciales). Se
renderizó con WeasyPrint y se verificó el texto página por página.

## 18. Reporte de interfaz (UI) — sitio público y paneles (19 de diciembre de 2026)

Nuevo `docs/informes/2026-12-19-reporte-ui-frontend.md`: auditoría estática de
`frontend/src` (estilos, rejillas, tablas, botones, desbordes, capas, menús y
accesibilidad), con 10 hallazgos (2 de gravedad A, 4 de B y 4 de C), cada uno con
ubicación `archivo:línea`, explicación y la corrección concreta; tabla de
comportamiento por ancho de pantalla (320/375/768/1024), inventario de lo que ya
está bien hecho y plan de corrección ordenado. El más grave: los filtros de
Empresas y el tablero por etapa usan fondos claros con textos claros dentro del
panel oscuro (contraste ~1:1). La validación visual en navegador queda pendiente
del entorno del propietario.

## 19. Correcciones de interfaz (UI-01 a UI-10) — 19 de diciembre de 2026

Aplicadas las diez correcciones del reporte de UI (`docs/informes/
2026-12-19-reporte-ui-frontend.md` §8): contraste de los filtros de Empresas y
del tablero por etapa (pasados al tema oscuro del panel con las variables `--p-*`),
capas del chat y las ventanas flotantes (los fondos a `z-index: 1200` y botones
flotantes ocultos con `body:has(...)` mientras hay un formulario abierto), regla
única de `.panel-row-actions`, respeto de `prefers-reduced-motion` en el panel,
trampa de foco en el cajón móvil del sitio, cierre del menú del panel con Escape,
escala de capas documentada y normalizada en `global.css`, nombre de usuario
truncado en vez de oculto a 420px y botón de cierre de las ventanas sin `float`.
Archivos tocados: `styles/panel.css`, `styles/global.css`, `components/Header.astro`
y `components/PanelApp.tsx`. Verificación: sintaxis sin errores (esbuild); la
revisión visual en navegador (320/375/768/1024 px) queda pendiente del entorno
del propietario (`docs/08` §9).
