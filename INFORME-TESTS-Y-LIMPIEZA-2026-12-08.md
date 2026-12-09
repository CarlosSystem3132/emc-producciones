# Informe de pruebas, verificación y limpieza por fases

**Proyecto:** Plataforma Comercial EMC — Expo El Alto 2027
**Fecha:** 8 de diciembre de 2026
**Alcance:** Fases 0 a 4 (Fase 5 y 6 fuera de alcance)

---

## 1. Método

Regla aplicada: **no instalar nada en el entorno**. Por eso esta revisión se hizo con
**pruebas lógicas, referencias de imports y análisis estático**, no con la suite
funcional (ver §7 Límites).

Herramientas (propias, solo stdlib de Python, entregadas en `tools/audit/`):

| Comprobación | Qué hace |
|---|---|
| `python3 -m compileall` | Sintaxis de todo `.py` del backend |
| `audit_py.py imports` | Todo `import`/`from … import` resuelve; **el símbolo importado existe** en el módulo destino; imports sin uso; **ciclos** entre módulos |
| `audit_py.py dead` | Funciones/clases sin ninguna referencia en el proyecto (índice completo, no por fase) |
| `audit_py.py dupes` | Funciones con **cuerpo AST idéntico**, constantes repetidas y **colisiones de rutas** (método + prefijo + path) |
| `audit_web.py` | Igual para `frontend/`: imports relativos que resuelven, paquetes vs `package.json`, imports/exports sin uso, funciones duplicadas |
| Validación n8n | JSON válido, zona horaria, rutas `/v1/internal/*`, ausencia de secretos |
| Revisión manual | Código vs `docs/02–09` y `AGENTS.md` (reglas de precio, estados, bloqueo, permisos, auditoría, privacidad) |

Cada fase se analizó, corrigió y reverificó **por separado**, en orden.

---

## 2. Resultado por fase

### Fase 0 — Fundamentos ✅

| Hallazgo | Corrección |
|---|---|
| `core/business_hours.py`: `business_hours_between` **sin ningún consumidor** (30 líneas). Su docstring además prometía que «7 días de inactividad» se mide sobre el calendario laboral, pero `docs/06` AF-02 lo define como días de reloj y el código cumple la especificación | Función eliminada y docstring ajustado a la regla real («4 horas laborales») |
| `core/scope.py`: subconsulta de empresas de la cartera **repetida 4 veces** y lógica de leads propios repetida 2 veces | Helpers únicos `_owned_company_ids()` y `_owned_lead_ids()`; comportamiento idéntico |

Falso positivo explicado: `tests/conftest.py::apply_migrations` es un fixture autouse de
pytest (lo invoca pytest por nombre).

### Fase 1 — Núcleo comercial ✅

| Hallazgo | Corrección |
|---|---|
| `imports/router.py`: creación de importación idéntica ×2 (admin/ejecutivo), serialización de filas idéntica ×3, confirmación casi idéntica ×2 | Helpers `_import_payload`, `_create_import`, `_confirm_import`; los 4 endpoints quedan delegando |
| `companies/router.py`: `admin_create_company` y `exec_create_company` idénticos salvo el `origin` | `_create_company_response()` |
| `leads/router.py`: `admin_list_leads` y `exec_list_leads` casi idénticos | `_list_leads()` (misma superficie y parámetros) |
| `companies/repository.py`: `build_contact()` solo llamaba a `_build_contact()` | Una sola función pública `build_contact()` |
| `settings/router.py`: import local redundante de `Event` (ya importado arriba) y **diccionario del evento duplicado ×2** | Import eliminado; serializador `event_out()` en `settings/schemas.py` |
| `outbound/service.py`: `_phone_digits()` **duplicaba** `companies.repository.normalize_phone` (su propia docstring lo admitía) | Uso de la función centralizada |
| `assignment/schemas.py`: **archivo completo sin importadores** y `leads.schemas.lead_item_out` sin uso | Archivo y función eliminados |
| `stands/service.py`: rama `elif` inalcanzable (condición complementaria exacta del `if`) | `else` explícito |
| Tests: helper `_lead()` / `_lead_for()` **idéntico** en `test_fase1_oportunidades.py` y `test_fase1_precio.py` | `conftest.seed_lead()` compartido |

### Fase 2 — Sitio, panel del ejecutivo y automatización ✅

| Hallazgo | Corrección |
|---|---|
| `outbound/service.py::record_automation_run` **duplicaba** `internal/router.py::_record` (escritura de `automation_runs`) y estaba sin uso | Implementación única `internal/service.record_automation_run()`; el router `internal/` queda más delgado (regla 4 de `AGENTS.md`) |
| **Frontend: `lib/format.ts` era código muerto** mientras 12 componentes reformateaban fechas e importes **inline** (`new Date(...).toLocaleString('es-BO')`, `Number(...).toLocaleString(...)`) en ~30 sitios | Consolidación en `formatDateTime`, `formatDate`, `formatNumber`, `formatMoney`; los helpers se ajustaron para **conservar la salida visual actual** |
| `downloadCsv` **implementado dos veces** (ImportCompaniesPanel, ReportsPanel) con mecánica de blob/enlace repetida, y a la vez `downloadBlob`/`toCsv` estaban sin uso | Ambos usan `downloadBlob`/`toCsv`; un tercer serializador CSV inline (descarga de errores de importación) también pasó por `toCsv` |
| `PanelApp.tsx`: lista de las 10 etapas **copiada 3 veces** | `SEGUIMIENTO_ORDER` (+ `.slice(2)` para el embudo) |
| Etiquetas de etapa/estado mostradas con `replaceAll('_',' ')` («negociacion», «propuesta enviada») ignorando `SEGUIMIENTO_LABELS`/`STAND_STATUS_LABELS` | Uso de los mapas: recupera «Negociación» y «Propuesta enviada» conforme a `docs/03` §3.2 |
| `timeAgo`, `standLabel`, `PROBLEM_CODES` sin uso | Eliminados |

**n8n (3 workflows):** JSON válidos · timezone `America/La_Paz` · rutas
`/v1/internal/{tick, outbond/claim, outbound/{id}/result, documents/{id}/pdf, alerts/system}`
conformes a `docs/06` §3 · credenciales **solo por referencia** (`httpHeaderAuth`
nombrado) y URL base por `$env.API_BASE_URL` → **sin secretos en el repositorio** ✓

### Fase 3 — Documentos e invitaciones ✅

| Hallazgo | Corrección |
|---|---|
| `documents/service.py`: `_fmt_money()` y `_saludo()` eran **envoltorios triviales** de `doc_context.fmt_money` / `doc_context.saludo` | Llamada directa (5 puntos) |
| **Defecto funcional:** la variable `stand.zona` (`docs/07` §5) entregaba el **id de zona** en el contexto agregado y en el correo N1, mientras el resto del sistema usa el nombre (p. ej. `public_stands_data`) | `_aggregate_context` recibe `zone_names` y publica el **nombre**; el N1 (`stands/service._render_n1`) también; el contexto de ejemplo dejó de mostrar «zona: 1» |
| Lookup de `ExecutiveProfile` con `select(...).where(ExecutiveProfile.user_id == …)` verbose **repetido en 6 lugares** (documents, invitations ×2, reports, dashboard, stands) | `db.get(ExecutiveProfile, user_id)` (la PK es `user_id`) |

Hallazgos **revisados y no corregidos** (comportamiento legítimo):
- `templates/models.py::Layout`: es el modelo de la tabla `layouts` definida en
  `docs/04` §1.4; se registra en `Base.metadata` para Alembic aunque hoy no tenga consultas.
- `design/render_test.py` importa `fitz` (PyMuPDF): `docs/09` §8 lo declara como
  dependencia **exclusiva de esa herramienta de muestras**, fuera de `requirements.txt` a propósito.

### Fase 4 — Chat ✅

Sin correcciones. Verificado contra `AGENTS.md` y `docs/04` §7/§8:
- Defensa de entrada (`is_injection_attempt`) y de salida (`filter_reply`) ✓
- El agente recibe **solo datos públicos** (`approved_context`: FAQ, evento, inventario,
  paquetes) — regla «los datos de clientes reales no van a LLM gratuitos» ✓
- «La IA propone, el backend decide»: las herramientas se ejecutan en el backend antes
  de llamar al modelo ✓
- Degradación sin IA: `mensaje_sin_ia` con `LlmUnavailableError`; FAQ antes que el modelo ✓
- `public_display_status` es la fuente única de los 3 estados públicos, sin reimplentar ✓

---

## 3. Verificación final (evidencias)

| Comprobación | Resultado |
|---|---|
| `python3 -m compileall` (app, tests, scripts, alembic) | **OK, sin errores** |
| Referencias de imports backend (símbolos, ciclos, sin uso) | **0 hallazgos** |
| Código muerto backend | 1 (`Layout`, justificado arriba) |
| Funciones con cuerpo idéntico backend | **0 grupos** |
| Colisiones de rutas (método + prefijo + path) | **0** |
| Imports/exports frontend | **0 hallazgos** |
| Superficie de la API | **intacta**: en todo el diff solo se movió 1 decorador de ruta, idéntico antes y después |
| n8n | JSON válidos, sin credenciales ni secretos |

**Volumen:** 35 archivos, +280 / −395 líneas (−115 netas).

---

## 4. Mapa de correcciones por tipo

- **Código duplicado eliminado:** serializadores de importación ×3 → ×1; creación de
  empresa ×2 → ×1; listado de oportunidades ×2 → ×1; `record_automation_run` ×2 → ×1;
  `_phone_digits` vs `normalize_phone`; `build_contact` vs `_build_contact`; helper de
  test ×2 → ×1; evento dict ×2 → ×1; `downloadCsv` ×2 → `downloadBlob`; CSV inline ×3 → `toCsv`;
  formato de fecha/importe inline ×~30 → `lib/format`.
- **Código innecesario eliminado:** `assignment/schemas.py`, `lead_item_out`,
  `business_hours_between`, `timeAgo`, `standLabel`, `PROBLEM_CODES`, imports redundantes.
- **Redundancia reducida:** envoltorios triviales (`_fmt_money`, `_saludo`),
  subconsultas repetidas en `core/scope.py`, lookups verbose de perfil.
- **Defecto de lógica corregido:** `stand.zona` con id en vez de nombre (documentos y N1).

---

## 5. Límites y pendientes (importante)

1. **La suite funcional NO se ejecutó.** El entorno no tiene `pytest`, `sqlalchemy` ni
   `fastapi` instalados y la regla de esta tarea prohíbe instalar. Las **116 pruebas**
   registradas en `docs/09` §8 deben re-ejecutarse en el entorno con Docker
   (`docker compose --profile testing` + `python -m pytest`) **antes de dar por cerrada
   la limpieza**.
2. **`npm run build` tampoco se ejecutó** (`frontend/node_modules` ausente; `npm install`
   está prohibido por la misma regla). Las ediciones de frontend fueron reemplazos de
   expresiones completas, verificadas con análisis estático de imports/exports y
   revisión de diff, pero el build de Astro debe confirmarse en CI.
3. Cambios de **salida visual** deliberados y mínimos: etiquetas de etapas con la forma
   documentada («Negociación» en vez de «negociacion») y el precio por m² del panel del
   plano redondeado a 2 decimales. El resto del formato visible se conservó tal cual.
4. Recomendación para la Fase 5: los reportes CSV ya usan `toCsv`/`downloadBlob`
   centralizados; mantener esa única vía.

## 6. Cómo reproducir esta verificación

```bash
python3 -m compileall -q backend/app backend/tests backend/scripts backend/alembic
python3 tools/audit/audit_py.py . imports --scope backend/
python3 tools/audit/audit_py.py . dead   --scope backend/
python3 tools/audit/audit_py.py . dupes  --scope backend/
python3 tools/audit/audit_web.py frontend imports
python3 tools/audit/audit_web.py frontend dead
```
