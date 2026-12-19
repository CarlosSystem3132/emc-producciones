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
