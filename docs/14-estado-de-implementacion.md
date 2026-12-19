# Estado real de la implementación

**Fecha:** 17 de diciembre de 2026 · **Alcance:** inventario verificado del código frente a `docs/01`–`docs/13`

---

## 0. Qué es este documento

`docs/01` a `docs/13` son la **especificación**: definen cómo debe ser la plataforma.
Este documento describe **cómo está el código hoy** y qué desviaciones existen frente
a esa especificación. No modifica ni deroga ninguna regla: si algo aquí discrepa de
`docs/01`–`docs/13`, **prevalecen esos documentos y `docs/12`**.

Se usa como línea base para el trabajo por fases: primero se deja constancia del
estado real y después se corrige fase a fase (`docs/09` §1).

## 1. Cómo se verificó

- Revisión estática del repositorio completo (código, migraciones, despliegue, workflows n8n y documentos).
- Suite `backend/tests` ejecutada con las versiones fijadas de `docs/10`.
- Herramientas de calidad del proyecto (`ruff`, `mypy` con la configuración de `backend/pyproject.toml`).

Entorno de validación: **PostgreSQL 16.16** local (misma línea fijada en `docs/10`
§3) con las extensiones `citext`, `pg_trgm` y `unaccent`, y las dependencias de
Python del proyecto. Todo autocontenido en el entorno de trabajo; no se modificó
la instalación del sistema.

No se modifican datos de negocio ni se inventan valores: lo que los documentos no
definen queda registrado como pendiente de decisión del propietario.

## 2. Estructura real del repositorio

```
emc-producciones/
├── render.yaml · docker-compose.yml · .env.example · AGENTS.md · README.md
├── docs/                 01 … 13 · 14 (este documento)
├── backend/
│   ├── Dockerfile · requirements.txt · pyproject.toml · alembic.ini
│   ├── alembic/versions/ 0001 … 0017 (cadena lineal, sin bifurcaciones)
│   ├── app/
│   │   ├── main.py
│   │   ├── core/         business_hours · clock · config · db · deps · errors
│   │   │                 health · observability · pagination · public_guard · scope · security
│   │   └── modules/      24 módulos verticales (§3)
│   ├── scripts/seed_local.py
│   └── tests/            151 pruebas (§4)
├── frontend/             Astro: sitio público + páginas de panel
├── n8n/                  workflows/ (dispatch_outbound, error_notify) · README
├── templates/layouts/expoinco/
├── design/
└── tools/
```

Diferencias frente a `docs/02` §1.4:

- `core/` incorpora `business_hours.py`, `clock.py` y `public_guard.py` además de los
  módulos previstos. Son infraestructura transversal sin dominio, coherentes con la
  regla de `docs/02` §1.4; se documentan aquí porque el árbol de ese documento no
  los listaba.
- `modules/pricing/` solo tiene `service.py`, como prevé `docs/02` §1.4.
- `modules/assignment/` ya no lleva `schemas.py`: su único contenido
  (`assignment_out`) no tenía consumidor y se retiró en la Fase 5 (`docs/13`
  §12); la fila de `docs/02` §1.4 quedó actualizada.

## 3. Inventario de módulos

Fase según `docs/02` §1.4. «Implementado» significa que existe código funcional con
pruebas asociadas; no implica que cumpla la especificación (ver §5).

| Módulo | Archivos | Líneas | Fase | Estado |
|---|---|---|---|---|
| `auth` | models · schemas · service · router | 509 | 0 | Implementado |
| `users` | models · schemas · service · router | 444 | 1 | Implementado |
| `settings` | models · schemas · service · router | 361 | 1 | Implementado |
| `audit` | models · schemas · service · router | 135 | 1 | Implementado |
| `stands` | models · schemas · service · router | 1072 | 1 | Implementado |
| `packages` | models · schemas · router | 207 | 1 | Implementado |
| `companies` | models · schemas · repository · service · router | 848 | 1 | Implementado |
| `leads` | models · schemas · service · router | 1158 | 1 | Implementado |
| `reservations` | models · schemas · service · router | 549 | 1 | Implementado |
| `assignment` | models · schemas · service · router | 225 | 1 | Implementado |
| `duplicates` | models · schemas · service · router | 310 | 1 | Implementado |
| `imports` | models · schemas · service · router | 454 | 1 | Implementado |
| `pricing` | service | 93 | 1 | Implementado |
| `notifications` | models · service · router | 181 | 2 | Implementado |
| `dashboard` | service · router | 406 | 2 | Implementado |
| `outbound` | models · schemas · service · router · invitations · suppression | 1096 | 2–3 | Implementado |
| `internal` | models · router · service · tasks | 770 | 0 | Implementado (ver §5) |
| `templates` | models · schemas · service · router | 713 | 3 | Implementado |
| `documents` | models · schemas · service · router · context · pdf · templating | 1824 | 3 | Implementado |
| `chat` | models · schemas · service · router | 499 | 4 | Implementado (solo FAQ) |
| `faq` | models · schemas · service · router | 326 | 4 | Implementado |
| `files` | service · router | 227 | — | Implementado (archivos R2, `docs/08` §5) |
| `backup` | service · router | 299 | — | Implementado (descarga manual, `docs/04` §8) |
| `reports` | service · router | 323 | 5 | Implementado |

`files` y `backup` no figuraban en la tabla de `docs/02` §1.4 pero responden a
requisitos explícitos (`docs/04` §8 «Respaldos» y `docs/08` §5 «Archivos»); se dan
por incorporados en esa tabla.

`internal/` incorpora además `tasks.py`, que contiene las rutinas de `tick` y
`daily`, y `service.py` (`automation_runs`, salud de automatización). Los routers
siguen siendo delgados: delegan en `tasks` y en los servicios del dominio.

## 4. Pruebas

188 funciones de prueba en `backend/tests` que producen **198 casos** (hay
parametrizaciones). Todas en verde al cerrar la Fase 5.

| Archivo | Funciones | Área |
|---|---|---|
| `test_auth.py` | 15 | Fase 0 · autenticación, roles, bloqueo, refresco |
| `test_internal.py` | 5 | Fase 0 · `/v1/internal/*` exige `X-Internal-Key` |
| `test_health.py` | 2 | Fase 0 · salud |
| `test_fase1_estados_stand.py` | 10 | Fase 1 · máquina de estados y bloqueo atómico |
| `test_fase1_negociacion.py` | 8 | Fase 1 · negociación, confirmación, extensión y vencimiento |
| `test_fase1_stands_oportunidad.py` | 6 | Fase 1 · «Cambiar stand» y «Agregar stand» |
| `test_fase1_asignacion_cartera.py` | 4 | Fase 1 · cartera activa, cursor rotativo y concurrencia |
| `test_fase1_empresas_importacion.py` | 9 | Fase 1 · empresas, importación CSV, duplicados y exclusión |
| `test_fase1_oportunidades.py` | 9 | Fase 1 · etapas, actividades, reasignación y venta directa |
| `test_fase1_permisos.py` | 5 | Fase 1 · permisos entre ejecutivos |
| `test_fase1_precio.py` | 6 | Fase 1 · regla de precio, topes y snapshot |
| `test_fase1_aprobacion_importaciones.py` | 12 | Fase 1 · aprobación de importaciones de ejecutivos |
| `test_fase2_*.py` (3 archivos) | 26 | Fase 2 · solicitud pública, automatización |
| `test_fase3_*.py` (4 archivos) | 50 | Fase 3 · plantillas, documentos, invitaciones, correo entrante |
| `test_fase4_chat.py` | 12 | Fase 4 · chat solo FAQ |
| `test_fase5_observabilidad.py` | 3 | Fase 5 · logs JSON y Sentry |
| `test_fase5_respaldo.py` | 4 | Fase 5 · respaldo manual |
| `test_files.py` | 2 | Archivos |

> Se eliminó `test_fase2_scheduler.py` (8 funciones) al retirar el scheduler
> residente prohibido por `docs/12` DEC-12; ver `docs/13` §5.

## 5. Desviaciones detectadas

Severidad: **A** impide cumplir un criterio de salida o un escenario de aceptación;
**B** contradice una regla documentada pero tiene alcance acotado; **C** exactitud
documental o de comentarios.

| ID | Desviación | Referencia | Sev. | Estado |
|---|---|---|---|---|
| DEV-01 | Existe un scheduler residente en el proceso web (`internal/scheduler.py`, iniciado en el `lifespan` de `main.py`), con `tick` cada 5 minutos | `AGENTS.md` regla 4 · `docs/12` DEC-12 · `docs/02` §1.2 · `docs/06` §0.4 · `docs/10` §9 | A | **Corregido en Fase 0** |
| DEV-02 | `SCHEDULER_ENABLED` no figura en las variables de `docs/08` §5 y estaba activo en `render.yaml` y `.env.example` | `docs/08` §5 | B | **Corregido en Fase 0** |
| DEV-03 | Rutas internas `/v1/internal/tick` y `/v1/internal/daily` en vez de `/v1/internal/automation/tick` y `/automation/daily` | `docs/04` §6.5 · `docs/08` §11.1 · `docs/11` §8 | A | **Corregido en Fase 0** |
| DEV-04 | No existe `POST /v1/internal/inbound/ingest` (correo entrante y correlación) | `docs/04` §6.5 · `docs/06` AF-03B · EMC-012, EMC-013 | A | **Corregido en Fase 3** (API ya existía; se agrega `n8n/workflows/ingest_inbound.json`, `docs/13` §10) |
| DEV-05 | `tick` no procesa el vencimiento de negociación y su respuesta no cumple el contrato (`negotiations_expired`) | `docs/04` §6.5 · `docs/06` AF-02 · `docs/12` DEC-07 | A | **Corregido en Fase 1** |
| DEV-06 | `Reservation` no modelaba `negotiation_expires_at` ni los estados `bloqueo_temporal`, `en_negociacion`, `expirada`, `cancelada` de `docs/04` §7.5 | `docs/04` §1.3 · §7.5 · `docs/12` §3 | A | **Corregido en Fase 1** |
| DEV-07 | Aviso de bloqueo con minuto absoluto (`EXPIRING_ALERT_MINUTES = 20`) en vez de `hold.minutes − hold.warning_minutes` | `docs/06` AF-02 · `docs/12` §7 | B | **Corregido en Fase 1** |
| DEV-08 | Comentarios que afirman que el scheduler residente es el motor de tareas y que el latido pertenece a n8n | `docs/04` §6.5 · `docs/08` §11.1 | C | **Corregido en Fase 0** |
| DEV-09 | Referencia inexistente `docs/09 §18` en `auth/router.py` | `docs/09` (solo §1–§4) | C | **Corregido en Fase 0** |
| DEV-10 | Versión de la aplicación `0.2.0` en `main.py` y `0.1.0` en `pyproject.toml` | — | C | **Corregido en Fase 0** |
| DEV-11 | `docs/02` §1.4 describe `internal` como `models · router`, afirma que `reports` no tiene código y no lista `files` ni `backup` | `docs/02` §1.4 | C | **Corregido en Fase 0** |
| DEV-12 | `docs/11` §7.2 listaba la variable inexistente `AUTOMATION_INTERNAL_ENABLED` y afirmaba que las variables S3 no estaban conectadas, cuando el módulo `files` las usa | `docs/11` §7.2 · `docs/08` §5 | C | **Corregido en Fase 0** |
| DEV-13 | `structlog` y `sentry-sdk` figuran en `requirements.txt` (`docs/10` §5) pero no hay integración en el código y `SENTRY_DSN` no se lee en `core/config.py` | `docs/09` (observabilidad) | B | **Corregido en Fase 5** (`docs/13` §12) |
| DEV-14 | `mypy` en modo estricto (`backend/pyproject.toml`) reporta errores de tipado en módulos de fases 1–5 | `docs/09` (calidad) | B | **Corregido en Fase 5** (`docs/13` §12); `mypy` sin errores |
| DEV-15 | Faltaban las claves `hold.warning_minutes`, `negotiation.minutes` y `negotiation.warning_minutes` en el registro de ajustes: toda consulta a ellas fallaba con `unknown_key` | `docs/04` §1.1 · `docs/12` §7 | A | **Corregido en Fase 1** |
| DEV-16 | La liberación de una reserva descartaba el lead por defecto; AF-07 exige que permanezca en su etapa salvo descarte explícito con motivo | `docs/06` AF-07 · `docs/05` §2.5 | B | **Corregido en Fase 1** |
| DEV-17 | `invitations.mode` y `invitations.wait_hours` siguen como claves de ajuste y como regla en `outbound/invitations.py`, aunque `docs/12` las eliminó en v1.5 | `docs/12` DEC-10 · `docs/04` §7.5 | B | **Corregido en Fase 3** (residuos retirados de `seed_local.py` y del panel «Envíos»; `docs/13` §10) |
| DEV-18 | Faltaban `POST /leads/{id}/change-stand` y `POST /leads/{id}/add-stand` (admin y ejecutivo) | `docs/04` §6.3 y §6.4 | A | **Corregido en Fase 1** |
| DEV-19 | La importación ejecutiva expone `POST /imports/{id}/confirm` en vez de `/submit`, y faltan `/imports/pending`, aprobación/rechazo por fila y por lote | `docs/04` §6.3 y §6.4 · `docs/12` DEC-05 | A | **Corregido en Fase 1** |
| DEV-20 | `GET /leads` y `GET /leads/{id}` no devolvían `items` (stands y paquetes de la oportunidad) | `docs/04` §6.4 | A | **Corregido en Fase 1** |
| DEV-21 | `imports` e `import_rows` no modelan `submitted_by_exec_id`, `reviewed_by`, `reviewed_at`, `approved_at` ni `rejection_reason`, y sus estados no son los de `docs/04` §1.3 | `docs/04` §1.3 · `docs/12` §4 | A | **Corregido en Fase 1** |
| DEV-22 | `POST /imports/{id}/confirm` aceptaba importaciones de ejecutivo y podía crear sus empresas fuera de la cartera del remitente | `docs/04` §6.3 («solo carga administrativa») · `docs/12` DEC-05 | B | **Corregido en Fase 1** |
| DEV-23 | Una fila de importación sin correo, WhatsApp ni teléfono quedaba `con_contacto` aunque solo traiga el nombre del contacto | `docs/03` §3.2 | C | **Corregido en Fase 1** |
| DEV-24 | Comentarios de `faq/service.py` que afirman que una consulta sin coincidencia «pasa al agente de IA» | `docs/01` §3 · `docs/12` DEC-03 · `docs/06` AF-06 | C | **Corregido en Fase 4** (`docs/13` §11) |
| DEV-25 | El panel no exponía «Iniciar negociación», «Confirmar reserva» ni «Extender negociación», y la venta exigía una reserva confirmada que nada creaba: el flujo de `docs/05` §2.3 no podía cerrarse | `docs/03` §3.5 y §6.1 · `docs/05` §2.3-§2.5 · AF-07 · EMC-007/017/018/020 | A | **Corregido** (`docs/13` §13) |
| DEV-26 | Estados de reserva mal presentados: se comparaba `cancelado` frente al valor `cancelada` y `expirada`/`en_negociacion`/`bloqueo_temporal` se mostraban como «Reservado» | `docs/04` §1.3 y §7.5 · `docs/03` §0 | B | **Corregido** (`docs/13` §13) |
| DEV-27 | El CSV del ejecutivo llamaba `POST /imports/{id}/confirm` (inexistente en `/v1/exec`) en vez de `/submit` | `docs/04` §6.4 · `docs/12` DEC-05 · EMC-002 | A | **Corregido** (`docs/13` §13) |
| DEV-28 | La confirmación administrativa de importaciones enviaba un cuerpo sin `assignment_mode` (422) y el selector no ofrecía «Dejar sin asignar» | `docs/04` §4.1 · `docs/12` DEC-11 · `docs/03` §3.2 | B | **Corregido** (`docs/13` §13) |
| DEV-29 | No existe la bandeja de aprobación de las importaciones del ejecutivo (revisión por fila y en lote) | `docs/03` §3.2.1 · `docs/12` DEC-05 · EMC-003/004 | A | **Corregido** (`docs/13` §14) |
| DEV-30 | La tarjeta «Ocupación» sumaba ventas y reservas confirmadas en vez de stands `reservado`/`vendido`, y excluía las negociaciones en curso | `docs/01` (meta de ocupación) · `docs/04` §7.5 · `docs/03` §3.1 | B | **Corregido** (`docs/13` §15) |
| DEV-31 | La ventana de la oportunidad no ofrecía «Reasignar» ni la «línea de tiempo» de actividades | `docs/03` §3.2 · `docs/04` §6.3 | B | **Corregido** (`docs/13` §15) |
| DEV-32 | `docs/04` §6 sin documentar rutas existentes (`chat/config`, `public/rubros`, `exec/reservations`, `leads/{id}/activities`), con «CRUD» impreciso en inventario y con una ruta de contraseña inexistente bajo `/v1/exec` | `docs/04` §6.1, §6.3 y §6.4 | C | **Corregido** (`docs/13` §15) |

### 5.1 Defectos de ejecución detectados y corregidos

No son desviaciones de especificación sino errores que impedían el funcionamiento;
se corrigen al detectarlos, con independencia de la fase en la que trabajen:

| ID | Defecto | Efecto | Estado |
|---|---|---|---|
| INC-01 | `leads/service.py` llamaba `register_company_candidates(db, company_a=…, matches=…)` cuando la firma es `(db, company)` | `TypeError` (500) al crear una empresa desde la solicitud pública con coincidencias de duplicado | **Corregido** |
| INC-02 | `outbound/invitations.py` anotaba su retorno como `outbound_service.OutboundMessage`, nombre inexistente en ese módulo | Anotación inválida (sin efecto en ejecución, rompe `mypy`) | **Corregido** |
| INC-03 | `auth/service.py` usaba `Result.rowcount` y `core/config.py` tipaba `refresh_cookie_samesite` como `str` | Errores de `mypy` en módulos de Fase 0 | **Corregido en Fase 0** |
| INC-04 | `stands/service.py` encolaba el correo N1 construyendo `OutboundMessage` sin `from_address` ni `reply_to` (columna `NOT NULL`, DEC-07) | `NotNullViolation` al encolar N1 tras una liberación con plantilla publicada | **Corregido en Fase 2** (`docs/13` §9) |

### 5.2 Estado de las herramientas de calidad

| Herramienta | Estado | Detalle |
|---|---|---|
| `ruff check` | En verde | — |
| `mypy` (estricto) | 0 errores | Cero errores en el código y las pruebas de las fases 0 a 5. Los de `dashboard` (3), `chat`/`faq`/`test_fase4_chat` (8) y `files`/`reports`/`test_fase5_respaldo` (4) se corrigieron en las fases 2, 4 y 5 respectivamente (`docs/13` §9, §11 y §12) |
| `pytest` | **198 en verde** | 0 fallos (base PostgreSQL 16.16 local) |

La corrección de `mypy` avanza con cada fase: se cierran los errores de los módulos
que toca la fase. Los paquetes de tipos de `boto3` y `openpyxl` **no** se agregan
sin decisión del propietario (`docs/10` §2): mientras tanto la omisión está
declarada en `pyproject.toml`, igual que la de WeasyPrint.

## 6. Comprobado conforme en Fase 0

- Superficie de `/v1/auth` idéntica a `docs/04` §6.2 (7 endpoints).
- Argon2id, acceso de 15 minutos, refresh rotativo en cookie httpOnly, bloqueo de
  15 minutos tras 5 intentos, respuesta neutra en `/password/forgot`, token de
  restablecimiento de un solo uso y 30 minutos (`docs/04` §8).
- `/v1/internal/*` exige `X-Internal-Key` con comparación en tiempo constante (401).
- Migraciones `0001`–`0011` en cadena lineal; `password_reset_tokens` sin
  `updated_at`, como exige `docs/04` §1.1.
- Filtro de propietario centralizado en `core/scope.py` (`docs/04` §5).
- `requirements.txt` coincide exactamente con `docs/10` §6; `Dockerfile`,
  `docker-compose.yml` y `render.yaml` usan las imágenes y versiones fijadas.
- `/health` sin base y `/ready` con base (`docs/02` §1.3); cabeceras de seguridad y
  CORS estricto (`docs/04` §8).

## 7. Orden de trabajo

Una fase a la vez (`AGENTS.md` regla 13), cerrando las desviaciones de la fase antes
de pasar a la siguiente:

1. **Fase 0** — fundamentos: DEV-01, DEV-02, DEV-03, DEV-08, DEV-09, DEV-10, DEV-11, DEV-12. **Cerrada.**
2. **Fase 1** — núcleo comercial: DEV-05, DEV-06, DEV-07, DEV-15, DEV-16, DEV-18, DEV-20, DEV-19, DEV-21, DEV-22 y DEV-23 **cerrados**. Validación de estados, precio, asignación, importación y permisos frente a `docs/04` §1.8, §2, §3, §5. **Fase cerrada.**
3. **Fase 2** — sitio y panel del ejecutivo: AF-02. **Cerrada a nivel de código** (`docs/13` §9): AF-02/AF-03 y brechas verificadas por pruebas, INC-04 corregido, `mypy` limpio en los módulos de la fase. Pendiente operativo: correo real en Mailpit y Cron Jobs de Northflank (`docs/08` §9).
4. **Fase 3** — documentos e invitaciones: DEV-04 (correo entrante) y DEV-17 (claves `invitations.mode` y `invitations.wait_hours`). **Cerrada a nivel de código** (`docs/13` §10): workflow `ingest_inbound`, pestaña «Respuestas entrantes» y claves obsoletas retiradas. Pendiente operativo: prueba real de IMAP y build de Astro.
5. **Fase 4** — chat solo FAQ: DEV-24 **cerrado** (`docs/13` §11); AF-06, panel «Chat y FAQ» y limpieza de sesiones verificados frente a `docs/03` §1.4 y §3.10 y `docs/04` §7, con `mypy` limpio en `chat`, `faq` y sus pruebas. **Fase cerrada** (19 de diciembre de 2026). Pendiente operativo: build de Astro y revisión visual del widget (`docs/08` §9).
6. **Fase 5** — reportes y endurecimiento: DEV-13 y DEV-14 **cerrados** (`docs/13` §12); observabilidad conectada (logs JSON y Sentry condicionado a `SENTRY_DSN`) y `mypy` estricto en cero. **Fase cerrada** (19 de diciembre de 2026). Pendiente operativo: `SENTRY_DSN`, prueba de carga y lista de `docs/08` §9.
7. **Fase 6** — aceptación.

### 7.1 Contradicción documental resuelta en Fase 1

`docs/04` §7.5 y `docs/06` §4 listaban los estados de reserva sin `reservado`,
mientras que `docs/04` §1.3 (restricción `CHECK`), §4.2, `docs/06` AF-07 y el
escenario EMC-020 de `docs/12` lo usan como estado de la reserva confirmada. Al
prevalecer `docs/12`, se implementan los seis estados de §1.3 y ambas listas se
corrigieron en esta entrega. El estado `reservado` del **stand** (ocupación durante
la negociación) y el de la **reserva** (confirmación del cliente) son conceptos
distintos, como aclara `docs/04` §7.5.

Cada entrega actualiza este documento y, si cambia el comportamiento, el documento
afectado (`AGENTS.md`, «Forma de trabajo con el dueño»).
