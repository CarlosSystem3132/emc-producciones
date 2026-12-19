# Informe de validación — código frente a documentación

**Fecha:** 19 de diciembre de 2026 · **Alcance:** `backend/`, `frontend/`, `tools/audit/`
**Motivo:** cierre de las fases 4 y 5 (`docs/14` §7) y alineación del código con `docs/01`–`docs/14`.

---

## 1. Verificación automatizada

| Herramienta | Comando | Resultado |
|---|---|---|
| Pruebas funcionales | `cd backend && python -m pytest` | **197 casos en verde** (187 funciones; PostgreSQL 16.16) |
| Estilo | `ruff check .` | Sin hallazgos |
| Tipos | `mypy .` (estricto) | **0 errores** en 177 archivos |

Las pruebas corren contra una base PostgreSQL 16 real (`emc_test`) con las
extensiones `citext`, `pg_trgm` y `unaccent`, como exige `docs/08` §10.

## 2. Auditorías estáticas (`tools/audit`)

Herramientas sin dependencias externas, ejecutadas sobre el repositorio tal como
se entrega. La lectura de sus resultados debe considerar lo siguiente: son
auditorías heurísticas y **no modelan el `sys.path` de la aplicación**
(los imports absolutos `app.*` y `tests.*` se reportan como «no resuelve») ni el
descubrimiento de pruebas de pytest (las funciones de prueba aparecen como
«sin uso»).

### 2.1 Backend (`audit_py.py`)

| Subcomando | Hallazgos | Interpretación |
|---|---|---|
| `imports` | 720 (566 con `--scope app`) | Casi todos falsos positivos del resolutor (`from app.modules… import …` no se resuelve en su modelo). Sin dependencias externas desconocidas: las registradas en `THIRD_PARTY` coinciden con `requirements.txt` (`docs/10` §6) |
| `dupes` | 4 grupos | Constantes y helpers locales repetidos en archivos de pruebas (`INTERNAL_HEADERS`, cabeceras de clave interna). No hay rutas duplicadas (0) |
| `dead` | 208 en pruebas + 3 en `app/` | Las funciones de prueba se descubren por nombre con pytest. De los 3 hallazgos de `app/`, 2 eran código muerto real y 1 es un mapeo ORM necesario |
| `routes` | 190 rutas | Inventario, no hallazgo |

**Hallazgos reales corregidos en esta entrega:**

- `internal/service.last_run_at`: sin consumidor; su docstring describía una
  deduplicación de `daily` que en realidad se resuelve con `notifications.dedup_key`
  (AF-02). Retirado.
- `assignment/schemas.assignment_out`: serializador sin consumidor de
  `assignment_history`. Retirado con su archivo; `docs/02` §1.4 actualizado.
- `templates/models.Layout`: **no** es código muerto: mapea la tabla `layouts`
  de `docs/04` §1.4 y debe permanecer en el metadata de Alembic para que la
  revisión automática no proponga eliminarla. Se documentó en el modelo.

### 2.2 Frontend (`audit_web.py`)

| Subcomando | Hallazgos | Interpretación |
|---|---|---|
| `imports` | 0 | — |
| `dupes` | 0 grupos | — |
| `dead` | 34 exports | Mayoritariamente exports de tipos de TypeScript y constantes que la herramienta no rastrea como uso de tipos. Sin impacto funcional; se dejan sin cambios para no alterar la interfaz aprobada |

## 3. Alineación documental verificada

- `frontend/package.json` coincide con `docs/10` §6 (versiones exactas, incluidos
  `typescript` 7.0.2 y `tailwindcss` 4.3.5); se corrigió la nota desactualizada de
  `docs/10` §1.
- `backend/requirements.txt` coincide con `docs/10` §6.
- `design/` está en el repositorio (`EXPOINCO_PLANTILLA.html`, `render_test.py` y
  `samples/`); `docs/07` §1, §2 y §10 actualizados. La prueba de render requiere
  `fitz` (PyMuPDF), dependencia fuera de `docs/10`: pendiente de decisión del
  propietario.
- `docs/11` §7.2: `SENTRY_DSN` ya está conectado (`core/observability.py`).
- Pendiente de decisión del propietario: definir `SENTRY_DSN`, prueba de carga
  (k6/Locust, `docs/08` §8), verificación de entorno (`docs/08` §9) y build de
  Astro en su entorno.
