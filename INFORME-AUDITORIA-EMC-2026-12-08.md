# Informe de auditoría funcional — Plataforma Comercial EMC Expo El Alto 2027

**Fecha:** 8 de diciembre de 2026
**Repositorio:** `emc-producciones` (rama `main`, punto de partida: commit `250ef5a`)
**Alcance:** verificación y corrección de las funcionalidades de los roles contra
`docs/03` (especificación de paneles), `docs/05` (flujos por rol) y `docs/06`
(flujos de automatización), contrastando frontend ↔ backend.

**Método:** lectura y trazas de código (frontend Astro/React + API FastAPI +
plantillas PDF). No se instalaron dependencias ni se levantó el entorno Docker;
las verificaciones son lógicas y por referencia de código, no ejecución.

**Segunda pasada (mismo día):** se completaron los faltantes del rol
Administrador reportados en §3.3 (salvo los que dependen de R2 o de procesamiento
`.xlsx`, documentados en `docs/03` §4.6). Ver §3.3 y §3.4.

**Tercera pasada (mismo día):** auditoría y corrección del rol **Ejecutivo de
ventas** contra `docs/03` §4 y `docs/05` §2. Ver §4.

**Cuarta pasada (mismo día):** cierre de todos los pendientes restantes:
comprobantes y contratos como archivos (R2, `docs/08`), foto de perfil, logo de
«Tema y marca», importación `.xlsx` con mapeo de columnas y actualización de
`docs/04`. Ver §5.

**Estado por rol**

| Rol | Estado |
|---|---|
| Cliente (sitio público) | ✅ Auditado y corregido |
| Asignación de ejecutivo + constancia | ✅ Auditado y corregido |
| Administrador | ✅ Auditado y corregido (segunda pasada: faltantes cerrados salvo R2 y `.xlsx`) |
| Ejecutivo de ventas | ✅ Auditado y corregido (tercera pasada; quedan los pendientes de R2) |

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
- **§3.6 Plantillas** (completado en la segunda pasada): crear borrador, versiones, vista previa PDF y
  «Publicar versión» con confirmación; el backend impide publicar un contrato con
  cláusulas vacías.
- **§3.1 Inicio** (completado en la segunda pasada): tarjetas de ocupación, ventas, anticipos, avance de
  meta, embudo de seguimiento, alertas comerciales y alertas del sistema.
- **§3.2 Empresas** (completado en la segunda pasada): importar CSV con plantilla y vista previa,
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

### 3.3 Faltantes detectados (primera pasada) — estado tras la segunda pasada

| Área | Falta | Estado |
|---|---|---|
| **§3.11 Reportes** | Ocupación, ventas, seguimiento/embudo, desempeño por ejecutivo, origen de leads + filtros + CSV | ✅ Implementado en la segunda pasada (endpoints nuevos + sección «Reportes») |
| **§3.6 Plantillas** | Editor por bloques, «Insertar variable», validador, interruptor «Bloqueado» por cláusula, «Duplicar», «Archivar», «Restaurar versión», «Marcar predeterminada» | ✅ Implementado en la segunda pasada |
| **§3.6 Plantillas** | Tema y marca (logo, colores, textos de encabezado y pie, «Vista previa», «Publicar tema») | ✅ Cerrado en la cuarta pasada: logo cargable (R2) + colores y textos; tipografías fijas del layout (`docs/03` §3.6) |
| **§3.2 Empresas** | Vista tablero por etapa; filtros en chips (ejecutivo, rubro, país, origen, con/sin contacto, no contactar); acción masiva «Marcar No contactar» | ✅ Implementado en la segunda pasada |
| **§3.1 Inicio** | Filtro de fechas, «Exportar resumen» (CSV), carga por ejecutivo, ocupación por zona y tipo, contador en las alertas, duplicados pendientes, alerta de inactividad > 7 días | ✅ Implementado en la segunda pasada |
| **§3.5.1 Venta directa** | Moneda y fecha | ✅ Implementado en la segunda pasada (API + formulario) |
| **§3.5.1 Venta directa** | Comprobante (PDF/imagen) y contrato firmado | ✅ Implementado en la cuarta pasada: subida a R2 con validación de tipo y tamaño |
| **§3.2 Importar** | Carga `.xlsx` y mapeo de columnas | ✅ Implementado en la cuarta pasada (`POST /imports/parse` + paso de mapeo en el panel) |
| **§3.4 Paquetes** | «Reordenar» con arrastre y «Archivar» en lugar de eliminar | ✅ Implementado en la segunda pasada (arrastre + flechas; «Archivar» = desactivar sin eliminar) |
| **§3.9 Ejecutivos** | «Ver desempeño» | ✅ Implementado: abre Reportes filtrado por el ejecutivo |

### 3.4 Correcciones aplicadas en la segunda pasada (cierre del rol Administrador)

1. **Reportes (§3.11).** Nuevo módulo backend `reports` con
   `GET /v1/admin/reports`: ocupación por estado, zona y tipo; ventas con monto,
   anticipos y desglose por paquete, ejecutivo y rubro; embudo de seguimiento;
   desempeño por ejecutivo (oportunidades, abiertas, tiempo medio de primer
   contacto en horas, ventas, monto y meta) y origen de leads. Filtros de fecha
   (desde/hasta), ejecutivo, rubro y país; el panel exporta todo a CSV.
   Fecha de la oportunidad: se añadió `leads.created_at` (migración
   `0010_lead_created_at`); el tiempo de primer contacto se calcula como
   `first_contact_at − created_at`.
2. **Inicio (§3.1).** Filtro de fechas de ventas (recarga el dashboard con
   `since`/`until`), «Exportar resumen» (CSV con ocupación, ventas, embudo, carga,
   duplicados e inactividad), ocupación por zona y tipo, carga por ejecutivo,
   contador en «Alertas y acciones pendientes» y «Alertas del sistema», bloque
   «Duplicados pendientes» (con atajo a la cola de duplicados) y bloque «Sin
   actividad» (oportunidades abiertas sin actividad tras `alerts.inactive_days`,
   con la misma regla que `daily` en `docs/06` AF-02).
3. **Empresas (§3.2).** Filtros en chips: seguimiento, ejecutivo (con «Sin
   ejecutivo»), rubro, país, origen, con/sin contacto y «No contactar» (solo o
   excluidos), con «Limpiar filtros»; vista lista y **vista tablero por etapa**;
   acción masiva **«Marcar No contactar»** con motivo
   (`POST /v1/admin|exec/companies/bulk-do-not-contact`), que aplica AF-09:
   lista de exclusión y cancelación de envíos pendientes.
4. **Plantillas (§3.6).** Editor por bloques (id, tipo `texto` /
   `texto_formato` / `clausula`, contenido, agregar y quitar), interruptor
   **«Bloqueado» por cláusula**, **«Insertar variable»** (lista blanca de
   `docs/07` §5 servida por `GET /v1/admin/templates/variables`, inserta en el
   cursor del campo activo) y **validador** (rechaza `{% %}` y variables fuera de
   la lista blanca antes de guardar; el backend vuelve a validar al crear la
   versión). «Duplicar» (copia como borrador con su última versión), «Archivar»,
   «Restaurar versión» (vuelve a ser la vigente) y «Marcar como predeterminada».
   Renombrado de la plantilla desde el editor (`PATCH /v1/admin/templates/{id}`).
5. **Tema y marca (§3.6).** Colores dorado y oscuro y textos de encabezado y pie
   publicables desde «Tema y marca» («Publicar tema» guarda
   `templates.theme` en Configuración; «Vista previa» renderiza con el tema). El
   render inyecta los colores como variables CSS del layout (con tonos derivados
   del dorado) y los textos en `marca.*`. Logo y tipografías siguen fijos en el
   layout del repositorio, según la propia especificación.
6. **Venta directa (§3.5.1).** Campos **moneda** y **fecha** de la venta en el
   formulario y en el API (`DirectSale.currency`, `DirectSale.sale_date`); la
   fecha declarada se usa como `sold_at`/`reserved_at` de las reservas.
7. **Paquetes (§3.4).** «Reordenar» con **arrastre** (HTML5 nativo) y flechas
   ↑/↓ (`POST /v1/admin/packages/reorder` con la lista ordenada) y «Archivar
   paquete» en la ventana flotante (desactiva sin eliminar; con ventas la API ya
   impedía eliminar).
8. **Ejecutivos (§3.9).** «Ver desempeño» abre Reportes con el filtro del
   ejecutivo.

---

## 4. Rol Ejecutivo de ventas

Auditoría contra `docs/03` §4 (panel) y `docs/05` §2 (flujos), con el alcance de
cartera aplicado por `app.core.scope` en empresas, oportunidades, reservas y
documentos.

### 4.1 Verificado y correcto

| Funcionalidad | Evidencia |
|---|---|
| Cartera propia: empresas, leads, reservas y documentos filtrados por `scope` | `companies/leads/reservations/documents` (exec) |
| §4.1 Tarjetas (oportunidades activas, nuevas sin contactar, propuestas, reservas, ventas, monto) y progreso frente a la meta | `dashboard/service.py:executive_home` + Inicio del panel |
| §4.2 Agregar empresa, Importar CSV (queda en su cartera), Invitar, Exportar | `PanelApp`, `imports` (exec) |
| §4.3 Lista de reservas y ventas con «Abrir», «Liberar» y «Registrar venta»; «Reservar para un cliente» desde el lead | `PanelApp` + `reservations` (exec) |
| §4.4 Documentos: asistente de 4 pasos solo con empresas de su cartera y plantillas publicadas; «Descargar PDF» y «Enviar por correo» sin aprobación | `DocumentsPanel` + `documents` (exec) |
| §4.5 Perfil: nombre, cargo, experiencia, correo público y «Cambiar contraseña»; el WhatsApp lo cambia el administrador | `users/exec/profile`, Inicio de sesión y perfil |
| Etapas: «Descartado» exige motivo; descuento limitado a `discount.exec_max_pct` | `leads/service.py:set_stage`, `pricing/service.py` |
| Campana de notificaciones (asignación, bloqueo, expiración, reasignación, seguimiento) | `notifications` + AF-10 |

### 4.2 Correcciones aplicadas (10)

1. **«Hoy» no se mostraba** (§4.1: próximas acciones y vencidas). El Inicio ya
   renderiza `GET /v1/exec/home` → `today`, con marca de «vencida».
2. **Alerta de inactividad** en el Inicio del ejecutivo (§4.1):
   `executive_home` ahora incluye `inactive` (oportunidades abiertas sin
   actividad tras `alerts.inactive_days`, la misma regla que `daily` en AF-02).
3. **«Mis reportes» no existía** (§4.5): nuevo `GET /v1/exec/reports` y pestaña
   «Mis reportes» con ocupación general (lectura), mis oportunidades por etapa,
   mis ventas (monto, anticipos y por paquete), mi progreso frente a la meta,
   origen de mis leads y «Exportar CSV».
4. **Ventana de la empresa sin pestañas** (§4.2). Ahora tiene las seis pestañas
   de la especificación: **Resumen** (edición con «Completar datos»),
   **Seguimiento** (contactos con enlaces WhatsApp / Llamar / Correo, oportunidades
   con «Abrir seguimiento» y «Contacté por WhatsApp»), **Stands** (reservas de la
   empresa + «Reservar stand para esta empresa»), **Documentos**, **Envíos** e
   **Historial** (auditoría). Backend: `GET /v1/exec/companies/{id}/outbound`,
   `GET /v1/admin|exec/companies/{id}/history` y filtro `company_id` en la cola de
   envíos del administrador.
5. **«Marcar No contactar» (motivo)** en la ventana de la empresa (§4.2,
   §2.6 y AF-09), además de la acción masiva ya implementada.
6. **«Posible duplicado enviado a revisión del administrador»** al crear una
   empresa que ya existe (§4.2): el panel muestra el aviso con los candidatos de
   duplicado que devuelve el API.
7. **«Reservar para un cliente»** desde la ventana de un stand disponible
   (§4.3, §2.4) y desde la pestaña Stands de la empresa.
8. **Datos del cliente solo en stands propios** (§4.3): el ejecutivo ya no ve la
   empresa ni el ejecutivo de stands ajenos en la ventana del stand.
9. **«Registrar venta»** (§4.3): campos **moneda**, **referencia del comprobante**
   (obligatoria si hay anticipo, `docs/04` §2) y **motivo si ajusta el monto**
   (queda en las notas para auditoría). El API acepta `currency` y `proof_key` en
   `POST /reservations/{id}/sell`.
10. **Menú** (§4): «Mis reportes» añadido al panel del ejecutivo.

### 4.3 Pendientes del rol Ejecutivo — cerrados en la cuarta pasada

- **Comprobante y contrato firmado como archivos** (PDF/imagen): ✅ subida a R2
  (`docs/08`) con validación; la referencia en texto queda como respaldo.
- **Foto de perfil**: ✅ carga de archivo (`purpose=avatar`) hacia R2.
- **Carga `.xlsx` con mapeo de columnas**: ✅ ver §5.

---

## 5. Cierre de pendientes (cuarta pasada)

### 5.1 Almacenamiento de archivos (R2, `docs/08`)

- Nuevo módulo `files`: `POST /v1/{admin|exec}/files` (multipart: `file` +
  `purpose` = `comprobante` | `contrato` | `avatar` | `logo`; máx. 10 MB;
  contratos solo PDF) y `GET /files/url?key=` (URL firmada de lectura, 1 hora).
  La API media para validar el tipo y el tamaño y para no exponer credenciales;
  la configuración son `S3_ENDPOINT`, `S3_BUCKET`, `S3_KEY`, `S3_SECRET`
  (`docs/08` §5). Sin almacenamiento configurado responde
  `storage_not_configured` (503) y el panel ofrece la referencia en texto.
- **Comprobante y contrato**: los formularios «Registrar venta» (admin y
  ejecutivo) y «Venta directa» suben los archivos y guardan `proof_key` /
  `contract_key` en la reserva.
- **Foto de perfil**: el panel del ejecutivo sube la foto (`purpose=avatar`).
- **Logo de «Tema y marca»**: se sube (`purpose=logo`, solo administrador) y el
  render del PDF lo incrusta como **data URI** (el render es sin red,
  `docs/07` §7.6; `SafeFetcher` ahora permite `data` además de `file`). Sin R2,
  el PDF conserva el `logo.jpg` del layout.

### 5.2 Importación `.xlsx` y mapeo de columnas (`docs/03` §3.2)

- `POST /v1/{admin|exec}/imports/parse` acepta `.csv` o `.xlsx` (máx. 5 MB) y
  devuelve encabezados y filas (`.xlsx` con `openpyxl`, añadido a
  `requirements.txt`; se instala en el build de Docker, no en este entorno).
- El panel de importación añade el paso **«Mapeo de columnas»**: si los
  encabezados no son los de la plantilla, se elige a qué campo corresponde cada
  columna (mapeo automático por alias: «empresa», «país», «correo», «WhatsApp»…).
  El resto del flujo (asignación, vista previa con válidas / duplicados /
  errores, descarga de errores y confirmación) no cambia.

### 5.3 `docs/04` actualizado

- §6.1: `GET /event` documenta `limits.max_stands_per_request` y `aviso_datos`;
  nuevo `POST /requests/{code}/constancia-link`.
- §6.3: se documentan `GET /reports`, `POST /companies/bulk-do-not-contact`,
  `GET /companies/{id}/history`, `GET /companies/{id}/contacts`,
  `POST /packages/reorder`, las acciones de plantillas (`duplicate`, `archive`,
  `restore-version`, `default`, `variables`, `PATCH`), el filtro `company_id` de
  envíos y el grupo «Archivos» (`POST /files`, `GET /files/url`). «Tema y marca»
  queda documentado como `templates.theme` en `GET/PUT /settings/{key}`.
- §6.4: superficies del ejecutivo (envíos e historial de su cartera,
  `POST /imports/parse`, «Mis reportes» y archivos).

---

## 6. Decisiones y desviaciones que requieren tu revisión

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
5. **Migración `0010_lead_created_at`** (segunda pasada): añade `created_at` a
   `leads` para los filtros de fecha de Reportes y el tiempo de primer contacto.
   Las filas existentes reciben la fecha de la migración; ejecutar `alembic
   upgrade head` al desplegar.
6. **Reportes: semántica de fechas.** El filtro de fecha aplica a la creación de
   la oportunidad (`leads.created_at`) y a la fecha de venta
   (`reservations.sold_at`); la ocupación es el estado actual del inventario y no
   se filtra por fecha.
7. **Tema y marca** se publica desde Configuración (`templates.theme`), no como
   entidad nueva; «Publicar tema» es un `PUT /v1/admin/settings/templates.theme`.
   El logo ahora sí tiene carga binaria (R2); sin configuración de almacenamiento
   se usa el logo del diseño.
8. **«Archivar» paquetes** usa el flag `active` (el modelo no tiene estado
   `archivado`); «Archivar» = desactivar y dejar de ofrecer en el sitio, sin
   eliminar la fila.
9. **Comprobante con anticipo** (`docs/04` §2 lo exige): el formulario acepta el
   archivo (PDF/imagen) o, si el almacenamiento no está configurado, una
   referencia en texto. La validación de la API (`proof_required`) no cambió.

---

## 7. Próximos pasos sugeridos

1. **Configurar R2 en producción** (variables `S3_*` de `docs/08` §5): con ellas
   quedan operativas la carga de comprobantes, contratos, fotos y logo; sin
   ellas, todo funciona con referencias en texto y el logo del diseño.
2. **Ejecutar las suites de pruebas** (`emc_test` con Docker) y generar un PDF
   real con el tema publicado (esta sesión verificó sintaxis y lógica, no
   ejecución; no se instalaron dependencias).
3. Revisar los puntos de §6 que requieren tu decisión (recuperación de la
   constancia, extensión de la API pública, reasignación equitativa).
4. Reponer la sección «Respaldos» cuando el workflow `daily` publique el estado
   del respaldo (Fase 5, `docs/06` AF-11).

---

## Anexo — archivos modificados

### Primera pasada (13 archivos)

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

### Segunda pasada (cierre del rol Administrador)

**Backend**
- `backend/alembic/versions/0010_lead_created_at.py` — `created_at` en `leads`.
- `backend/app/modules/leads/models.py` — campo `created_at`.
- `backend/app/modules/reports/__init__.py`, `service.py`, `router.py` — módulo nuevo de Reportes (§3.11).
- `backend/app/main.py` — registro del router de reportes.
- `backend/app/modules/dashboard/service.py` — `duplicates_pending`, `inactive_items` («Sin actividad») en el dashboard (§3.1).
- `backend/app/modules/companies/schemas.py`, `router.py` — `BulkDoNotContact` y `POST /companies/bulk-do-not-contact` (AF-09).
- `backend/app/modules/packages/schemas.py`, `router.py` — `PackageReorder` y `POST /packages/reorder` (§3.4).
- `backend/app/modules/templates/schemas.py`, `router.py`, `service.py` — `PATCH` (nombre), `duplicate`, `archive`, `restore-version`, `default`, `variables`; validación de bloques al crear versión (§3.6).
- `backend/app/modules/settings/service.py` — clave `templates.theme` («Tema y marca»).
- `backend/app/modules/documents/service.py` — `_marca_context`: textos de marca y colores del tema en el render.
- `backend/app/modules/reservations/schemas.py`, `router.py`, `service.py` — `currency` y `sale_date` en la venta directa (§3.5.1).

**Frontend**
- `frontend/src/components/ReportsPanel.tsx` — sección «Reportes» nueva (filtros, cinco bloques y «Exportar CSV»).
- `frontend/src/components/PanelApp.tsx` — pestaña «Reportes»; Inicio (filtro de fechas, exportar resumen, zona/tipo, carga por ejecutivo, contadores, duplicados, inactividad); Empresas (chips, tablero, «No contactar» masivo); Paquetes (arrastre + flechas, «Archivar»); venta directa (moneda, fecha); «Ver desempeño».
- `frontend/src/components/TemplatesPanel.tsx` — editor por bloques, «Insertar variable», validador, cláusulas «Bloqueado», duplicar/archivar/restaurar/predeterminada y «Tema y marca».
- `frontend/src/lib/types.ts` — tipos de Reportes y campos nuevos del dashboard.
- `frontend/src/styles/panel.css` — estilos de chips, tablero y arrastre de paquetes.

**Plantillas PDF**
- `templates/layouts/expoinco/layout.html.j2` — inyección del CSS del tema (`tema_css`).

*Verificación de la segunda pasada: `py_compile` sobre todo el backend y
`alembic`, y análisis de sintaxis TS/TSX con el compilador TypeScript ya
presente en el sistema (27 archivos, sin errores de parseo). No se instalaron
dependencias ni se ejecutó el entorno.*

### Tercera pasada (rol Ejecutivo)

**Backend**
- `backend/app/modules/reports/service.py`, `router.py` — `GET /v1/exec/reports` («Mis reportes», §4.5).
- `backend/app/modules/dashboard/service.py` — `inactive_items` con alcance por ejecutivo; `executive_home` incluye `inactive` (§4.1).
- `backend/app/modules/reservations/schemas.py`, `service.py` y `stands/service.py` — moneda y `proof_key` al registrar la venta (§4.3).
- `backend/app/modules/outbound/router.py` — `GET /v1/exec/companies/{id}/outbound` y filtro `company_id` en la cola del admin (pestaña «Envíos»).
- `backend/app/modules/companies/router.py` — `GET /v1/admin|exec/companies/{id}/history` (pestaña «Historial»).
- `backend/app/main.py` — registro de `reports_exec` y `outbound_exec`.

**Frontend**
- `frontend/src/components/ReportsPanel.tsx` — modo «admin» / «ejecutivo» («Mis reportes»).
- `frontend/src/components/PanelApp.tsx` — «Hoy» e inactividad en el Inicio; ventana de la empresa con 6 pestañas; «Completar datos»; «Marcar No contactar» con motivo; aviso de duplicado al crear empresa; «Reservar para un cliente»; datos del cliente solo en stands propios; venta con moneda, comprobante (referencia) y motivo de ajuste; menú «Mis reportes».
- `frontend/src/lib/types.ts` — `ExecutiveReportData`, `inactive` en `ExecutiveHome`.

*Verificación de la tercera pasada: `py_compile` sobre todo el backend y análisis
de sintaxis TS/TSX (27 archivos, sin errores de parseo). Sin dependencias nuevas.*

### Cuarta pasada (cierre de pendientes)

**Backend**
- `backend/app/core/config.py` — configuración `S3_ENDPOINT`, `S3_BUCKET`, `S3_KEY`, `S3_SECRET` (`docs/08` §5).
- `backend/app/modules/files/__init__.py`, `service.py`, `router.py` — módulo nuevo de archivos: `POST /files` (comprobante, contrato, avatar, logo) y `GET /files/url` con URL firmada.
- `backend/app/main.py` — registro de `files_admin` y `files_exec`.
- `backend/app/modules/imports/service.py`, `router.py` — `parse_upload` (`.csv`/`.xlsx`) y `POST /imports/parse`.
- `backend/requirements.txt` — `openpyxl==3.1.5` (se instala en el build de Docker).
- `backend/app/modules/documents/pdf.py` — `SafeFetcher` permite `data` (logo como data URI, sin red).
- `backend/app/modules/documents/service.py` — `_logo_data_uri`: logo del tema incrustado en el PDF.
- `backend/app/modules/settings/service.py` — `logo_key` en `templates.theme`.
- `templates/layouts/expoinco/layout.html.j2` — `marca.logo` con respaldo al `logo.jpg` del diseño.

**Frontend**
- `frontend/src/lib/api.ts` — `apiUpload` (multipart con autenticación y renovación de token).
- `frontend/src/lib/errors.ts` — traducciones `storage_not_configured`, `file_too_large`, `unsupported_file`, `empty_import_file`.
- `frontend/src/lib/types.ts` — `FileUploadOut`, `ImportParseOut`.
- `frontend/src/components/ImportCompaniesPanel.tsx` — carga `.csv`/`.xlsx` con paso «Mapeo de columnas» (mapeo automático por alias).
- `frontend/src/components/PanelApp.tsx` — comprobante y contrato (archivos) en «Registrar venta» y «Venta directa»; foto de perfil cargable.
- `frontend/src/components/TemplatesPanel.tsx` — logo cargable en «Tema y marca».

**Documentación**
- `docs/04-modelo-de-datos.md` — §6.1, §6.3 y §6.4 al día con los endpoints nuevos.
- `docs/03-especificacion-de-paneles.md` — §3.2 y §4.6 reflejan el alcance real (`.xlsx`, mapeo, archivos, reportes).

*Verificación de la cuarta pasada: `py_compile` sobre todo el backend y análisis
de sintaxis TS/TSX (27 archivos, sin errores de parseo). No se instalaron
dependencias: `openpyxl` solo se declaró en `requirements.txt` para el build de
Docker.*
