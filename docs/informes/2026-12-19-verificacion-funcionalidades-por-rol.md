# Verificación de funcionalidades por rol — errores, huecos, duplicados y soluciones

**Fecha:** 19 de diciembre de 2026 · **Alcance:** `docs/05` (flujos por rol), `docs/03` (paneles y sitio), `docs/04` §6 (API)
**Método:** comparación de la superficie de API real (190 rutas, OpenAPI) contra `docs/04` §6; recorrido de cada flujo de `docs/05` contra backend y componentes de `frontend/src`; auditorías estáticas `tools/audit`. Suite funcional en verde (**197 casos**), `ruff` y `mypy` sin errores: los defectos listados están en la capa de interfaz y en la documentación, no en la lógica probada del backend.

---

## 1. Resumen por rol

| Rol | Flujo documentado | Estado |
|---|---|---|
| Cliente (sin cuenta) | Plano 3 estados, selección máx. 3 con opción de compra por stand, formulario corto (5 campos + Turnstile), constancia con cuenta regresiva, WhatsApp `wa.me`, chat FAQ, expiración del bloqueo | **Conforme** (`docs/03` §1, `docs/05` §1) |
| Ejecutivo | Inicio y alertas, cartera, importación CSV a aprobación, invitaciones, oportunidades y etapas, actividades, documentos, plano y reservas, negociación, venta | **Con fallos**: negociación y venta no accesibles (E-01, H-01); importación CSV rota (E-03) |
| Administrador | Configuración, inventario y paquetes, plantillas, envíos, duplicados, reasignación, venta directa, cancelación, aprobación de importaciones, chat y FAQ, reportes, auditoría, respaldos | **Con fallos**: aprobación de importaciones sin interfaz (E-04), modo «sin asignar» ausente (E-05), extensión de negociación sin interfaz (H-01) |
| Chat público | Solo FAQ, «Déjanos tus datos», WhatsApp | **Conforme** (cerrado en Fase 4) |

---

## 2. Errores (comportamiento incorrecto)

| ID | Dónde | Error | Efecto | Solución |
|---|---|---|---|---|
| **E-01** | `frontend/src/components/PanelApp.tsx:1969` + `backend/app/modules/reservations/service.py:182` | El formulario «Registrar venta» solo se renderiza con `reservation.status === 'reservado'`, pero solo `POST /reservations/{id}/confirm` («Confirmar reserva») produce ese estado y **no tiene interfaz**. Toda reserva nace en `bloqueo_temporal` (formulario público) o `en_negociacion` (`stands/{id}/reserve`) | **El ejecutivo no puede registrar ninguna venta** desde el panel; solo funciona la venta directa del administrador. Incumple `docs/05` §2.3.8, §4.3 y EMC-020 | Añadir «Confirmar reserva» (H-01) y habilitar el formulario de venta para la reserva confirmada; validar el resto igual que hoy |
| **E-02** | `PanelApp.tsx:1685` y `:1967` | Se compara `status === 'cancelado'`, pero la API devuelve `cancelada` (`docs/04` §1.3/§7.5); además `expirada`, `en_negociacion` y `bloqueo_temporal` se muestran como «Reservado» | Estados de reserva mal presentados al administrador y al ejecutivo (una reserva cancelada o expirada parece reservada) | Mapa único `RESERVATION_STATUS_LABELS` con los seis estados (`bloqueo_temporal`, `en_negociacion`, `reservado`, `vendido`, `expirada`, `cancelada`) en `lib/format.ts`, como `SEGUIMIENTO_LABELS` |
| **E-03** | `ImportCompaniesPanel.tsx:80` | El botón llama `POST {prefix}/imports/{id}/confirm` para ambos roles; para el ejecutivo esa ruta no existe (la documentada y implementada es `POST /imports/{id}/submit`, DEC-05) | El ejecutivo **no puede presentar su CSV** a aprobación (EMC-002): falla con error genérico | `user.role === 'admin' ? …/confirm : …/submit`; en el panel del ejecutivo mostrar el estado `pendiente_aprobacion`/`aprobada`/`rechazada` y los motivos por fila (`docs/03` §4.2) |
| **E-04** | Ausencia de componente | No existe bandeja de revisión: 0 llamadas a `GET /imports/pending`, `rows/{id}/approve|reject`, `approve-batch|reject-batch` | El administrador **no puede aprobar ni rechazar** las importaciones del ejecutivo (EMC-003/EMC-004, `docs/03` §3.2.1) | Nueva pestaña «Importaciones pendientes» en Empresas: filas con duplicado/error, Aprobar/Rechazar individual y en lote, motivo de rechazo |
| **E-05** | `ImportCompaniesPanel.tsx:94` | El selector de asignación solo ofrece «Equitativamente» o un ejecutivo; falta «Dejar sin asignar» | El modo `sin_asignar` (DEC-11, `docs/03` §3.2 paso 2) es inalcanzable desde la interfaz | Añadir la opción y enviar `assignment_mode: 'sin_asignar'` |
| **E-06** | `PanelApp.tsx:1493-1505` | La tarjeta «Ocupación» suma stands `vendido` + reservas con `status === 'reservado'`; excluye las reservas en `en_negociacion` que sí ocupan stands (`docs/04` §7.5) | Indicador por debajo de la realidad frente a la meta de `docs/01` («Ocupación = reservado + vendido» sobre 52) | Calcular sobre stands: `status ∈ {reservado, vendido}` (o usar `occupancy` de `GET /dashboard`) |

## 3. Huecos (documentado y no implementado)

| ID | Qué pide la documentación | Estado | Solución |
|---|---|---|---|
| **H-01** | **Ciclo de negociación**: «Iniciar negociación» (propietario, con bloqueo vigente), «Confirmar reserva», «Extender negociación» (solo admin, motivo y auditoría) — `docs/05` §2.3.5-2.3.6, §2.4, §2.5; `docs/03` §6.1; AF-07; EMC-007/017/018/020 | Backend completo y probado (`start-negotiation`, `confirm`, `extend-negotiation` en `reservations/router.py`); **0 llamadas desde el frontend** | Tres acciones en la ventana de la oportunidad/reserva, con reglas: iniciar solo en `bloqueo_temporal` vigente y por el ejecutivo propietario; extender solo admin con motivo; mostrar inicio, vencimiento, tiempo restante y aviso (`docs/03` §6.1) |
| **H-02** | «Reasignar» una oportunidad (`docs/03` §3.2, `POST /leads/{id}/reassign`) | Sin interfaz (solo reasignación masiva de empresas y de cartera) | Botón «Reasignar» en la ventana del lead con selector de ejecutivo |
| **H-03** | «Línea de tiempo» de la oportunidad (`docs/03` §3.2) | Solo se muestra «última actividad»; `GET /v1/exec/leads/{id}/activities` no se consume | Renderizar la lista de actividades en la pestaña Seguimiento |
| **H-04** | Rutas que la API expone y `docs/04` §6 no lista: `GET/PUT /v1/admin/chat/config` (`docs/03` §3.10), `GET /v1/public/rubros` (formulario §1.2), `GET /v1/exec/reservations` (§4.3), `GET /v1/exec/leads/{id}/activities` | Documentación incompleta | Añadirlas a las tablas §6.1, §6.3 y §6.4 |
| **H-05** | `docs/04` §6.3 promete «CRUD /stands» y «CRUD /zones» | No hay `DELETE` (correcto por dominio: se inhabilita con `enabled=false`; las zonas las referencian stands) | Precisar el texto: crear/leer/editar; la baja del stand es «Inhabilitar» |
| **H-06** | `docs/04` §6.4 lista `POST /v1/exec/password/change` | La implementación usa `POST /v1/auth/password/change` (§6.2) | Quitar la fila duplicada de §6.4 (o exponer el alias si se prefiere la superficie por rol) |

**Consecuencia crítica del conjunto:** con H-01 y E-01 sin resolver, el flujo comercial completo de `docs/05` §2.3 (oportunidad → negociación → reserva confirmada → venta) **no puede cerrarse desde los paneles**; solo funciona la venta directa del administrador.

## 4. Código duplicado

| Verificación | Resultado |
|---|---|
| `tools/audit/audit_py.py backend dupes --scope app` (funciones/métodos con ≥3 sentencias idénticas) | **0 grupos** |
| `tools/audit/audit_web.py frontend dupes` | **0 grupos** |
| Duplicación de catálogos en el frontend | **Sí, acotada**: opciones de etapa escritas a mano en 3 formularios de `PanelApp.tsx` (1779, 1985, 1993) y comparaciones sueltas de `status` en vez de mapas compartidos. Es el origen de E-02 |
| Routers admin/exec de oportunidades | Repiten superficie **por diseño** (`docs/04` §6.3: «mismas acciones que `/v1/exec/leads/{id}/*` sin filtro de propietario»); delegan en los mismos servicios. No requiere cambio |

**Solución:** centralizar en `lib/format.ts` los catálogos (`RESERVATION_STATUS_LABELS`, `STAGE_OPTIONS`) y reutilizarlos en formularios y etiquetas; manteniendo la cadena `router → service → repository` actual en backend (sin duplicación detectada).

## 5. Orden recomendado de corrección

1. **E-03 y E-05** (pequeños, desbloquean DEC-05/DEC-11): ajustar `ImportCompaniesPanel` y añadir «sin asignar».
2. **H-01 + E-01** (crítico): interfaz de negociación y venta — es el flujo que cierra el negocio.
3. **E-04**: bandeja de aprobación de importaciones ejecutivas.
4. **E-02 + duplicación de catálogos**: mapa único de estados.
5. **E-06, H-02, H-03**: indicadores, reasignar oportunidad y línea de tiempo.
6. **H-04, H-05, H-06**: solo documentación (`docs/04` §6).

Las correcciones 1–5 tocan `frontend/` (y ninguna regla de negocio del backend, que ya está implementada y probada). Antes de modificar archivos de interfaz se propone cada cambio al propietario (`AGENTS.md`, «Forma de trabajo»).

---

## 6. Correcciones aplicadas (19 de diciembre de 2026, `docs/13` §13)

| Hallazgo | Estado |
|---|---|
| E-01 Venta inaccesible | **Corregido**: «Confirmar reserva» deja la reserva en `reservado` y aparece «Registrar venta» |
| E-02 Estados de reserva mal etiquetados | **Corregido**: `RESERVATION_STATUS_LABELS` con los seis estados |
| E-03 Importación del ejecutivo rota | **Corregido**: usa `POST /imports/{id}/submit` y muestra el estado pendiente |
| E-05 Modo «sin asignar» y confirmación del admin | **Corregido**: tres modos y `assignment_mode` en el cuerpo (antes fallaba con 422) |
| H-01 Ciclo de negociación sin interfaz | **Corregido**: «Iniciar negociación», «Confirmar reserva» y «Extender negociación» (admin, con motivo y nuevo vencimiento), con inicio, vencimiento y tiempo restante |
| E-04 Bandeja de aprobación de importaciones | **Corregido** (DEV-29): «Importaciones pendientes» con revisión por fila y en lote, motivo de rechazo y acceso al posible duplicado |
| E-06 Indicador «Ocupación» | **Pendiente** |
| H-02 «Reasignar» oportunidad · H-03 línea de tiempo | **Pendientes** |
| H-04, H-05, H-06 (solo documentación) | **Pendientes** |

Verificación: sintaxis de los archivos modificados sin errores (esbuild), suite
backend completa en verde (197 casos), `ruff` y `mypy` sin cambios. El build de
Astro y la revisión visual corresponden al entorno del propietario.

---

## 7. Correcciones aplicadas — segunda tanda (19 de diciembre de 2026, `docs/13` §15)

| Hallazgo | Estado |
|---|---|
| E-06 Indicador «Ocupación» | **Corregido**: ocupación sobre stands (`reservado` + `vendido`), «Reservados» por stand y «Reservas» del ejecutivo con las activas |
| H-02 «Reasignar» oportunidad | **Corregido**: acción en la ventana de la oportunidad (solo administrador) |
| H-03 Línea de tiempo | **Corregido**: actividades con tipo, fecha, resumen y próxima acción; ruta `GET /leads/{id}/activities` también en `/v1/admin` |
| H-04/05/06 Documentación | **Corregido** en `docs/04` §6: rutas sin documentar añadidas, «CRUD» de inventario precisado y ruta de contraseña aclarada |
| Decisión «fecha» de la carga | **Resuelta por recomendación**: `imports.created_at` (migración `0017`) + `docs/04` §1.3 actualizado |
| Duplicación de catálogos | **Corregido**: opciones de formularios centralizadas en `lib/format.ts` |

Con esta tanda quedan cerrados **todos** los hallazgos del informe salvo los
pendientes operativos del propietario (build de Astro, verificación de entorno de
`docs/08` §9 y prueba de carga de §8).
