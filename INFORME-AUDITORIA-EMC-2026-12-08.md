# Informe de auditoría funcional — Plataforma Comercial EMC Expo El Alto 2027

**Fecha:** 8 de diciembre de 2026
**Repositorio:** `emc-producciones` (rama `main`, punto de partida: commit `250ef5a`)
**Alcance:** verificación y corrección de las funcionalidades de los roles contra
`docs/03` (especificación de paneles), `docs/05` (flujos por rol) y `docs/06`
(flujos de automatización), contrastando frontend ↔ backend.

**Método:** lectura y trazas de código (frontend Astro/React + API FastAPI +
plantillas PDF). No se instalaron dependencias ni se levantó el entorno Docker;
las verificaciones son lógicas y por referencia de código, no ejecución.

**Estado por rol**

| Rol | Estado |
|---|---|
| Cliente (sitio público) | ✅ Auditado y corregido |
| Asignación de ejecutivo + constancia | ✅ Auditado y corregido |
| Administrador | ✅ Auditado y corregido (quedan faltantes de alto volumen) |
| Ejecutivo de ventas | ⏳ Pendiente de auditar |

---

## 1. Rol Cliente (sitio público)

### 1.1 Verificado y correcto

| Funcionalidad | Evidencia |
|---|---|
| Plano con 3 estados y actualización cada 15 s | `InteractivePlano.tsx` + `stands/service.py:public_display_status` |
| Filtros por zona, tipo y solo disponibles | `InteractivePlano.tsx` |
| Opción de compra por stand (básico / Oro / Platino / Diamante); el paquete es individual e **incluye** el stand y **reemplaza** su precio | `publicState.ts:priceOf`, `packagesForStand` (`applies_to`) |
| Máximo de stands por solicitud | `publicState.ts` + backend `hold.max_stands` |
| Formulario flotante único (5 campos) con validaciones | `PublicRequestModal.tsx` |
| Turnstile, honeypot y límite de tasa | `leads/router.py` → `core/public_guard.py` |
| Código `EMC-xxxxx`, cuenta regresiva del bloqueo y datos del ejecutivo en la confirmación | `leads/service.py:create_web_request` + `utils/countdown.ts` |
| Enlace `wa.me` con texto y código de referencia | `leads/service.py:_whatsapp_link` |
| Bloqueo atómico de stands (todo o nada) con respuesta 409 | `create_web_request` (transacción + rollback) |
| Bloqueo vencido se lee como Disponible sin depender de n8n | `stands/service.py:public_status` (evalúa `hold_expires_at` en cada lectura) |
| Chat: FAQ → IA → respuesta fija, 500 caracteres, sugerencias, «Dejar mis datos», «Nueva conversación», aviso de respuestas automáticas | `ChatWidget.tsx` + `chat/service.py` (AF-06, guard anti-inyección) |

### 1.2 Correcciones aplicadas

1. **Origen del lead siempre era `web`.** El botón de WhatsApp y el chat no
   enviaban `origin` ni `conversation_id`, por lo que la conversación del chat no
   se vinculaba al lead (AF-01 y AF-06). → `types.ts`, `publicState.ts`,
   `ChatWidget.tsx`, `PublicRequestModal.tsx`.
2. **El estado «Vendido» no se distinguía en el plano**: la clase CSS `.sold`
   existía sin usarse y la leyenda no lo mostraba (`docs/03` §0 exige Vendido en
   rojo). → `InteractivePlano.tsx`, `global.css`.
3. **No existía la «Bandeja de selección»** (`docs/03` §1.1) y **no se podía
   quitar un stand elegido**. Ahora muestra stands, opción, precio, total
   referencial y «Quitar». → `InteractivePlano.tsx`, `global.css`.
4. **Sin stands no se abría WhatsApp automáticamente** ni quedaba «Abrir
   WhatsApp» de respaldo (`docs/03` §1.3). → `PublicRequestModal.tsx`.
5. **El 409 no volvía al plano** (`docs/03` §1.2): ahora ofrece «Volver al
   plano» con refresco inmediato de disponibilidad (evento `emc:refresh-stands`).
6. **Aviso de tratamiento de datos** estaba sobre el botón; la spec lo pide
   debajo y con el texto `aviso_datos` configurado por el administrador.
7. **`ChatAction` y `ChatReplyOut` se importaban pero no existían** en
   `types.ts` (el build pasaba porque `import type` se borra).
8. **Descarga de la constancia PDF rota en producción**: el enlace era relativo
   (`/v1/public/requests/...`) y el sitio estático y la API viven en dominios
   distintos. Corregido con `apiUrl()`. Ver §2.
9. **Ventana del stand convertida en modal** (escritorio centrado / móvil a
   pantalla completa, se cierra con Escape), según `docs/03` §0.2.
10. **`hold.max_stands` y `aviso_datos` publicados** en `GET /v1/public/event`;
    el sitio ya no tiene el máximo fijo en 3.
11. **Recuperación de la constancia** por código después de cerrar la página
    (`docs/05` §1.1): «¿Ya tiene una solicitud? Recupere su constancia».

### 1.3 Pendientes del rol Cliente

- **Ninguno funcional.** Quedan dos observaciones menores:
  - El aviso legal depende de `PUBLIC_PRIVACY_URL` para el enlace (el texto sí
    sale de Configuración).
  - El máximo de stands se toma de `GET /v1/public/event`; si se cambia
    `hold.max_stands` en el panel, el sitio lo respeta automáticamente.

---

## 2. Asignación de ejecutivo y constancia

### 2.1 Verificado

- **Sí se asigna un ejecutivo al reservar.** `assignment/service.py:assign_lead`:
  - conserva al ejecutivo si la empresa ya tiene propietario (`docs/05` §1.1.4);
  - si no, elige por **equidad real**: menor carga (leads fuera de `vendido` y
    `descartado`), desempate por lead más antiguo, con
    `pg_advisory_xact_lock` para solicitudes simultáneas (`docs/04` §3);
  - registra `assignment_history` + auditoría `lead_asignado`;
  - deja la empresa a nombre del ejecutivo asignado;
  - sin candidatos: lead sin asignar y alerta crítica al administrador.
- El ejecutivo llega al cliente por los tres canales: ventana de confirmación,
  enlace `wa.me` con su número y código, y correo de confirmación (§5.6, que sí
  incluía nombre, WhatsApp y correo).

### 2.2 Corrección aplicada

La constancia **no incluía los datos del ejecutivo** (`docs/03` §5.2.4 pide
nombre · cargo · WhatsApp · correo); el snapshot solo guardaba el nombre y el
cuerpo del PDF ni siquiera lo mostraba. Al comparar con su plantilla resultó que
el documento era una versión recortada, así que quedó conforme a §5.2 completo:

| Punto §5.2 | Antes | Ahora |
|---|---|---|
| 1. Empresa · Correo · WhatsApp | no aparecía | ✅ |
| 2. Tabla de stands: código, zona, tipo, área, paquete, valor referencial | solo lista de códigos | ✅ (valor = paquete o stand, `docs/04` §1.8) |
| 3. Validez del bloqueo hasta fecha y hora | solo «30 minutos» | ✅ |
| 4. Ejecutivo: nombre · cargo · WhatsApp · correo | **solo nombre** | ✅ |

Archivos: `documents/service.py` (snapshot + cuerpo + `validez_hasta`),
`leads/service.py` (pasa los stands con su paquete y el perfil del ejecutivo),
`templates/layouts/expoinco/document.css` (estilo de la tabla).
Si no hay ejecutivo disponible, el punto 4 muestra «Por asignar».

---

## 3. Rol Administrador

### 3.1 Verificado y correcto

- **§3.8 Envíos** completo: Cola + «Cancelar envío», Exclusión (agregar/quitar),
  Cuentas de envío (tope diario, «Enviar correo de prueba»), Invitaciones (modo,
  horas de espera, lote, intervalo, ventana).
- **§3.10 Chat y FAQ**: CRUD de FAQ, asistente IA (prompt, reglas, límites,
  mensaje sin IA), proveedores Gemini / Groq / OpenRouter con «Probar conexión»,
  conversaciones con transcripción y «Convertir en lead».
- **§3.12 Configuración**: 10 secciones (Empresa, Reservas, Precios, Horario,
  Evento, Documentos, Textos legales, Rubros, Usuarios, Respaldos).
- **§3.13 Auditoría**: filtros por acción y entidad, «Exportar» CSV, solo lectura.
- **§3.7 Documentos**: asistente de 4 pasos (Empresa → Plantilla → Contenido y
  precio → Vista previa y acción), «Descargar PDF», «Enviar por correo»,
  «Anular», filtros por tipo y estado.
- **§3.6 Plantillas** (parcial): crear borrador, versiones, vista previa PDF y
  «Publicar versión» con confirmación; el backend impide publicar un contrato con
  cláusulas vacías.
- **§3.1 Inicio** (parcial): tarjetas de ocupación, ventas, anticipos, avance de
  meta, embudo de seguimiento, alertas comerciales y alertas del sistema.
- **§3.2 Empresas** (parcial): importar CSV con plantilla y vista previa,
  invitar selección, exportar CSV, reasignación masiva, cola de duplicados con
  «Vincular / Mantener distintas / Fusionar / Dejar en revisión».

### 3.2 Correcciones aplicadas (10)

1. **«Cancelar venta / reserva»** no existía en el panel aunque la API sí la
   tenía (`POST /v1/admin/reservations/{id}/cancel`): ahora está en la ventana de
   la reserva, solo administrador, con **motivo\*** y etapa destino del lead
   (`docs/03` §3.5, `docs/05` §3.6).
2. **«Liberar stand»** enviaba siempre `descartado`; ahora elige la etapa
   destino (`docs/05` §2.5: «Descartado o una etapa anterior»).
3. **Venta directa: monto calculado** con la regla de `docs/04` §1.8 (el paquete
   reemplaza el precio del stand), **editable con motivo** (el motivo queda en
   las notas para auditoría) y **confirmación** antes de registrar (§3.5.1).
4. **Venta directa con empresa nueva**: el API ya aceptaba `company`
   (`DirectSaleCompany`, con revisión de duplicados) y el formulario solo dejaba
   elegir existente. Ahora ambas opciones (razón social, país, NIT, rubro).
5. **«Crear stand»** (§3.3): código, zona, ubicación visible, tipo, área,
   precio por m², `map_ref` y notas.
6. **«Ajustar precio masivo»** (§3.3): filtro por zona y tipo, **vista previa**
   (cuántos stands se afectan) y confirmación.
7. **«Crear paquete»** (§3.4): nombre, descripción, precio, moneda, beneficios,
   aplica a, orden y activo.
8. **Columnas de la lista de empresas** (§3.2): Rubro · Ejecutivo · Seguimiento ·
   Última actividad · Contacto ✓/— (antes solo país/ciudad y etapa).
9. **Ventana del stand** (§3.3): añadidos tipo, precio total, **cuenta regresiva
   del bloqueo**, **empresa y ejecutivo** del stand y **«Historial»**
   (`GET /v1/admin/stands/{id}/events`).
10. **Ejecutivos** (§3.9): **«Reasignar cartera»** hacia otro ejecutivo (con
    confirmación) y campos **experiencia** y **meta de ventas** que el API ya
    aceptaba.

### 3.3 Faltantes detectados (no implementados)

| Área | Falta | Estado |
|---|---|---|
| **§3.11 Reportes** | Ocupación, ventas, seguimiento/embudo, desempeño por ejecutivo, origen de leads + filtros + CSV | No existe **ni en frontend ni en backend** (`docs/03` §4.6 lo marca Fase 5) |
| **§3.6 Plantillas** | Editor por bloques, «Insertar variable», validador, interruptor «Bloqueado» por cláusula, «Duplicar», «Archivar», «Restaurar versión», «Marcar predeterminada», tema y marca | Hoy es un textarea JSON; el API tampoco expone esas acciones |
| **§3.2 Empresas** | Vista tablero por etapa; filtros en chips (ejecutivo, rubro, país, origen, con/sin contacto, no contactar); acción masiva «Marcar No contactar» | El API tiene filtros parciales; la acción masiva no existe |
| **§3.1 Inicio** | Filtro de fechas, «Exportar resumen» (CSV), carga por ejecutivo, ocupación por zona y tipo, contador en las alertas, duplicados pendientes, alerta de inactividad > 7 días | |
| **§3.5.1 Venta directa** | Comprobante (PDF/imagen) y contrato firmado; moneda y fecha | El API no tiene esos campos; los archivos requieren R2 (`docs/08`) |
| **§3.2 Importar** | Carga `.xlsx` y mapeo de columnas | Documentado como pendiente en `docs/03` §4.6 |
| **§3.4 Paquetes** | «Reordenar» con arrastre (hoy el orden es un campo numérico) y «Archivar» en lugar de eliminar | |
| **§3.9 Ejecutivos** | «Ver desempeño» | Depende de Reportes |

Los documentos del proyecto (`docs/03` §4.6) reconocen varios de estos como
pendientes de la implementación local, de modo que código y documentación
coinciden en que no están hechos.

---

## 4. Decisiones y desviaciones que requieren tu revisión

1. **Seguridad de la recuperación de la constancia.** El código de solicitud es
   secuencial (`EMC-{id:05d}`), por lo que la descarga solo con código permitiría
   bajar constancias ajenas (empresa, correo, WhatsApp). Se exige **código +
   correo de la solicitud**, con límite de tasa y respuesta 404 idéntica exista o
   no el código. Si prefieres acceso solo con código, se puede cambiar.
2. **Dos extensiones de la API pública** que `docs/04` §6.1 no documenta:
   - `GET /v1/public/event` ahora devuelve `limits.max_stands_per_request` y
     `aviso_datos`.
   - Nuevo `POST /v1/public/requests/{code}/constancia-link`.
   → Propongo actualizar esa tabla en `docs/04`; no la edité sin tu aprobación.
3. **Reasignar cartera «equitativa»** (`docs/03` §3.9): el API solo permite
   reasignar hacia un ejecutivo elegido; la opción equitativa no está soportada.
4. **El PDF de la constancia no se renderizó en ejecución** (no se levantó
   Docker); la verificación es de datos y plantilla, no visual.

---

## 5. Próximos pasos sugeridos

1. **Rol Ejecutivo** (`docs/03` §4 y `docs/05` §2): auditoría equivalente.
2. **Reportes** (§3.11): es el faltante más grande y requiere endpoints nuevos.
3. **Editor de plantillas por bloques** (§3.6) con variables y cláusulas.
4. **Filtros y vista tablero de empresas** (§3.2) + acción masiva «No contactar».
5. **Comprobante y contrato en ventas**: habilitarlo cuando se configure R2.
6. Actualizar `docs/04` §6.1 con las dos extensiones de la API pública.

---

## Anexo — archivos modificados (13)

**Backend**
- `backend/app/modules/documents/service.py` — constancia conforme a `docs/03` §5.2.
- `backend/app/modules/leads/router.py` — `POST /v1/public/requests/{code}/constancia-link`.
- `backend/app/modules/leads/schemas.py` — esquema `ConstanciaRecover`.
- `backend/app/modules/leads/service.py` — `signed_constancia_for_contact`, paso de paquetes y perfil al crear la constancia.
- `backend/app/modules/settings/router.py` — `GET /v1/public/event` con `limits` y `aviso_datos`.

**Frontend**
- `frontend/src/components/ChatWidget.tsx` — origen `chat`, `conversation_id`.
- `frontend/src/components/InteractivePlano.tsx` — 3 estados, bandeja de selección, ventana flotante del stand.
- `frontend/src/components/PanelApp.tsx` — 10 correcciones del panel de administrador.
- `frontend/src/components/PublicRequestModal.tsx` — origen, WhatsApp automático, 409, aviso legal, recuperación de constancia, enlace PDF absoluto.
- `frontend/src/lib/publicState.ts` — origen/conversación, refresco del plano, máximo de stands configurable.
- `frontend/src/lib/types.ts` — tipos `origin`, `conversation_id`, `ChatAction`, `ChatReplyOut`, `PublicEvent`.
- `frontend/src/styles/global.css` — estilos de bandeja, ventana del stand, recuperación.

**Plantillas PDF**
- `templates/layouts/expoinco/document.css` — tabla de stands de la constancia.

*Verificación de sintaxis: `py_compile` en los archivos Python y balance
estructural del JSX. No se ejecutaron las suites de pruebas (requieren el
entorno Docker con `emc_test`).*
