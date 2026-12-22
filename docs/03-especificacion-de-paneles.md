# Especificación de paneles y sitio público

## Plataforma Comercial EMC Expo El Alto 2027

Versión 1.5 · 16 de diciembre de 2026 · Flujos: `05`. Datos y API: `04`. Plantillas: `07`.

`*` = obligatorio. «Confirma» = diálogo de confirmación. Textos en español con claves de traducción.

---

## 0. Reglas de interfaz (sitio y paneles)

1. **Todo es responsive** (móvil, tablet y escritorio).
2. **Ventanas flotantes, no cambio de pantalla.** Al seleccionar una empresa, un stand, un documento o un formulario, se abre una ventana flotante (modal centrado en escritorio; hoja a pantalla completa en móvil) con los detalles y las acciones. Las listas permanecen detrás. Aplica también a los formularios del sitio público.
3. **Listas compactas:** máximo 5–6 columnas visibles, filtros en chips colapsables, paginación por cursor; el resto de datos vive en la ventana flotante.
4. **Sitio público:** no se reconstruye; se reutilizan estructura, estilos y componentes actuales. Plano, precios y paquetes se leen de la API y se administran desde el panel.
5. **Plano gráfico e interactivo** (sitio y paneles): el mismo plano SVG de la página, en tamaño ajustado, con zoom y desplazamiento. Al tocar un stand se abre su descripción flotante.
6. Errores de negocio con mensaje claro y acción sugerida; nunca errores técnicos al público.
7. Acciones destructivas con confirmación y motivo si afectan estados o ventas. Cada ventana de detalle tiene pestaña «Historial» (`audit_log`).

**Estados del stand**

| Estado | Sitio público | Paneles |
|---|---|---|
| Disponible | Disponible (verde) | Disponible (verde) |
| Bloqueado temporal | Reservado | Reservado (bloqueado X min) (ámbar, con cuenta regresiva) |
| Reservado | Reservado | Reservado (azul) |
| Vendido | Vendido (rojo) | Vendido (rojo) |
| Inhabilitado | No se muestra | Gris, solo administrador |

**Estados de la empresa — tres dimensiones separadas** (`docs/01` §5.7)

Los estados de la empresa **no están unificados**: la ficha y las listas muestran tres dimensiones independientes.

| Dimensión | Forma | Ejemplo |
|---|---|---|
| **Informativo** | Badges de tipos de documento alcanzados (automático) | ✓ Invitación, ✓ Constancia, ✓ Propuesta, ✓ Contrato |
| **Venta** | Estado del proceso comercial | En prospección · Reservado · En negociación · Vendido · Descartado |
| **Seguimiento** | Actividades (cantidad y última) | «3 actividad(es) · última: correo» |

La ventana flotante de la empresa los muestra en su cabecera; el filtro de la lista de Empresas es por **Estado de venta**. El ejecutivo mostrado en Empresas, Oportunidades, Reservas y Ventas es el mismo (propietario de la empresa).

---

## 1. Sitio público

### 1.1 Plano y selección

| Elemento | Función |
|---|---|
| Plano | Existente; 3 estados (Disponible, Reservado, Vendido); se actualiza cada 10–15 s |
| Filtros | Zona, tipo, solo disponibles |
| Ventana flotante del stand | Código, zona, tipo, 9 m², precio, beneficios básicos, estado. «Seleccionar» (máximo 3; deshabilitado si no está disponible) |
| Opción de compra (por stand) | «Stand con paquete básico» o uno de los paquetes (Oro, Platino, Diamante) aplicables al tipo. Cada paquete es individual: no exige más stands. El paquete incluye el stand y reemplaza su precio |
| Bandeja de selección | Stands elegidos con su opción y total referencial (sin sumar paquete y stand) |
| Sección de paquetes | Existente; precio y beneficios desde la API |
| «Continuar solicitud» | Abre el formulario flotante con stands y paquetes elegidos; la API registra la empresa y asigna un ejecutivo al enviarlo |

Si un stand cambia de estado mientras se mira, el plano se actualiza y, si estaba seleccionado, avisa «Este stand ya no está disponible» y lo quita.

### 1.2 Formulario flotante (único, corto)

Se abre desde «Continuar solicitud», desde «Solicitar información» en el encabezado (escritorio/móvil), desde el botón flotante de WhatsApp y desde el chat. Mantiene el detalle de stands y paquetes elegidos. Solo pide:

| Campo | Validación |
|---|---|
| Nombre de la empresa* | 2–150 caracteres |
| Correo* | Formato válido; minúsculas |
| Rubro* | Rubros activos; incluye «Otro» |
| País* | Bolivia, Perú, Brasil, Argentina, Otro |
| WhatsApp* | E.164 con prefijo de país (`phonenumbers`) |

Más Turnstile y honeypot. Debajo del botón, aviso con enlace al tratamiento de datos. El ejecutivo completa los demás datos al contactar al cliente.

Botón «Enviar» (`POST /v1/public/requests`). Errores: 409 «Uno de los stands ya no está disponible» (vuelve al plano); 429 «Demasiados intentos, vuelve a intentar en unos minutos»; validación por campo.

### 1.3 Confirmación (ventana flotante)

Código de solicitud (EMC-00123) · cuenta regresiva (solo con stands) · datos del ejecutivo (nombre, cargo, WhatsApp, correo) o canal general de EMC cuando no exista ejecutivo elegible · «Descargar constancia (PDF)» (solo con stands; incluye empresa, stand, paquete, precio aplicado, ejecutivo y vencimiento) · «Escribir a mi ejecutivo por WhatsApp» (`wa.me` con mensaje y código) · aviso «Esta solicitud está sujeta a validación y no constituye una venta confirmada.» Sin stands (botón de WhatsApp o chat), se abre WhatsApp automáticamente y queda «Abrir WhatsApp» como respaldo.

### 1.4 Chat flotante

Burbuja que abre y minimiza; bienvenida; caja de texto (máx. 500 caracteres); **respuestas solo desde preguntas frecuentes (sin IA)**; sugerencias rápidas («Precios», «Paquetes», «Ver plano», «Hablar con un ejecutivo»); «Déjanos tus datos» (abre el formulario flotante); «Hablar con un ejecutivo» (deriva al WhatsApp del ejecutivo); «Nueva conversación»; aviso «Respuestas de preguntas frecuentes; la información final la confirma un ejecutivo».

---

## 2. Acceso (todos los roles)

Un único formulario solicita correo y contraseña; la API determina el rol y abre el panel correspondiente, sin selector ni segunda pantalla de acceso. El administrador entrega las credenciales del ejecutivo. La sesión se restaura al recargar mediante cookie httpOnly de refresco; el token de acceso de la pestaña permite recuperar el panel durante su vigencia si el navegador no reenvía la cookie. Cinco intentos fallidos bloquean 15 min · Recuperar contraseña (mensaje neutro,
`POST /password/forgot`) · Restablecer contraseña con enlace de un solo uso de
30 minutos (`POST /password/reset`), que además revoca las sesiones abiertas. El primer ingreso abre directamente el panel; no se exige un cambio de contraseña.

Estructura común de paneles: barra superior (logo, búsqueda global por empresa, contacto o código, campana de notificaciones, menú de usuario), menú lateral colapsable con botón hamburguesa en móvil. El contenido principal conserva su ancho y los formularios largos se desplazan dentro de su ventana modal.

---

## 3. Panel del Administrador

Menú: Inicio · Empresas · Plano e inventario · Paquetes · Reservas y ventas · Plantillas · Documentos · Envíos · Ejecutivos · Chat y FAQ · Reportes · Agentes IA · Configuración · Auditoría.

### 3.1 Inicio

Tarjetas: ocupación por estado sobre 52, avance de meta (reservado + vendido), ventas y anticipos. Embudo de seguimiento, leads nuevos sin primer contacto, carga por ejecutivo, ocupación por zona y tipo. Filtro de fechas y «Exportar resumen» (CSV).
**Alertas** (lista con contador; clic abre la empresa o el recurso): stand por expirar, lead sin primer contacto, oportunidad o reserva sin actividad, duplicados pendientes, bloqueos y negociaciones por vencer, sistema (n8n detenido, Cron atrasado o cuenta de envío con error).

### 3.2 Empresas

**Lista:** columnas Empresa · Rubro · Ejecutivo · **Seguimiento** · Última actividad · Contacto (✓/—). Filtros en chips: **seguimiento** (sin seguimiento, invitada, nuevo, contactado, interesado, propuesta enviada, negociación, reservado, vendido, descartado), ejecutivo, rubro, país, origen, con/sin contacto, no contactar. Vista lista y vista tablero por etapa.
Botones: «Nueva empresa», «Importar» (asistente flotante), «Invitar» (selección), «Exportar» (CSV), masivas («Reasignar», «Marcar No contactar»). Pestaña «Duplicados» (cola de pares).

**Ventana flotante de la empresa** (al hacer clic en una fila):

| Pestaña | Contenido y acciones |
|---|---|
| Resumen | Datos editables (razón social, NIT, rubro, país, departamento, ciudad, web, redes, ejecutivo, No contactar con motivo); bloque «Reserva actual» con los stands que la empresa seleccionó y su estado; contactos (agregar, editar, principal, correo inválido); seguimiento actual |
| Seguimiento | Oportunidades con stands, opción de compra, precio y descuento; línea de tiempo; «Registrar actividad» (tipo*, resumen*, próxima acción), «Cambiar etapa» («Descartado» exige motivo), «Iniciar negociación», «Confirmar reserva» (cliente confirmó formalmente), «Extender negociación» (solo administrador, motivo obligatorio), «Reasignar», «Contacté por WhatsApp», «WhatsApp», «Llamar», «Correo» |
| Stands | Stands seleccionados por oportunidad con su estado (en lenguaje claro y color). Mientras la oportunidad está en negociación y vigente: muestra fecha límite y aviso; «Cambiar stand» (por otro disponible → el nuevo queda Reservado y el anterior Disponible; el paquete se conserva) y «Agregar stand» (disponible → Reservado). Un stand vendido no se cambia; un stand bloqueado por otro (30 min), reservado o vendido no se selecciona |
| Documentos | Lista y «Generar documento» (asistente de 3.7.1) |
| Envíos | Correos enviados a la empresa con nombre legible («Invitación por correo (texto plano)", «Constancia de reserva", «Correo de seguimiento (N1)", «Aviso interno»…) y su estado |
| Historial | Auditoría |

**Importar** (ventana en 4 pasos): 1 plantilla CSV descargable y carga (`.csv`, máx. 5 MB; columnas: empresa, rubro, nombre del contacto, cargo, correo, WhatsApp, teléfono, ciudad, país); 2 elegir «Repartir por menor cartera activa», «Asignar a un ejecutivo» o «Dejar sin asignar»; 3 vista previa (válidas, con error, posibles duplicados) y «Descargar errores»; 4 confirmar y ver resumen. Las empresas nuevas elegibles generan invitación inicial en cola. Empresas sin correo, WhatsApp ni teléfono quedan «sin contacto». La carga es **solo CSV contra la plantilla fija**.

**Duplicados:** comparación lado a lado con «Vincular al existente», «Mantener como distintas», «Fusionar» (confirma) y «Dejar en revisión».

### 3.2.1 Importaciones pendientes de aprobación

Bandeja del administrador con archivo, ejecutivo remitente, fecha, filas válidas, duplicados, errores y estado. La ventana flotante permite revisar cada fila, abrir el posible duplicado y **Aprobar** o **Rechazar** individualmente; también permite seleccionar filas y ejecutar aprobación/rechazo masivo. La aprobación crea solo empresas nuevas válidas en la cartera del ejecutivo remitente y encola invitación inicial cuando existe correo válido y no hay exclusión. El rechazo conserva la fila y el motivo en el historial de importación. Ningún correo se envía mientras la fila esté pendiente.

### 3.2.2 Reglas de cartera y asignación

La asignación automática utiliza el número de empresas activas (`prospecto`, `en_gestion`, `cliente`) por ejecutivo, no el número de leads. El administrador puede elegir reparto equitativo, un ejecutivo específico o dejar sin asignar en sus importaciones. Una empresa existente conserva siempre su propietario salvo reasignación administrativa explícita y auditada.

### 3.3 Plano e inventario

| Elemento | Función |
|---|---|
| Plano interactivo | Todos los estados de paneles; clic en un stand abre la **ventana flotante del stand** |
| Ventana del stand | Código, zona, ubicación visible del plano, tipo, área, precio, beneficios básicos, estado y cuenta regresiva, empresa y ejecutivo, «Editar», «Cambiar estado» (estados permitidos de `04` §2; motivo*; confirma), «Inhabilitar/Habilitar», «Historial» |
| Lista de stands | Código, zona, tipo, precio, estado, empresa; filtros por zona, tipo y estado |
| «Crear stand» | Código*, zona*, ubicación visible, tipo*, área* (9), precio por m²*, referencia del plano (`map_ref`)*, notas |
| «Ajustar precio masivo» | Sobre una selección, con vista previa (confirma) |

Todo cambio se refleja en el sitio público.

### 3.4 Paquetes

Lista (nombre, precio, descripción, aplica a, activo) y ventana flotante de edición: nombre*, descripción, precio* (reemplaza el del stand), beneficios* (viñetas ordenables), aplica a* (interior, exterior o ambos), activo*, orden. Botones «Crear», «Editar», «Activar/Desactivar», «Reordenar». Un paquete con ventas se desactiva, no se elimina. Los cambios se reflejan en el sitio.

### 3.5 Reservas y ventas

Lista: código, empresa, stand, paquete, estado, monto, ejecutivo. Ventana flotante: datos, comprobante y contrato, historial; «Iniciar negociación», «Confirmar reserva» (cliente confirma formalmente), «Confirmar venta», «Liberar/cancelar» (motivo obligatorio; no descarta automáticamente el lead), «Cancelar venta» (solo administrador; motivo*), «Exportar» (CSV), «Registrar venta directa».

**3.5.1 Venta directa** (solo administrador; stands vendidos fuera del flujo web, sin bloqueo ni reserva):

| Campo | Oblig. |
|---|---|
| Empresa (existente o nueva: razón social*, rubro*, país*; avisa de duplicados) | * |
| Contacto (nombre, cargo, correo, WhatsApp) | — |
| Stand(s) disponibles y opción de compra de cada uno (stand con paquete básico o paquete) | * |
| Ejecutivo que cerró la venta | * |
| Monto total (calculado con `04` §1.8; editable con motivo) | * |
| Anticipo, moneda, fecha, comprobante (PDF o imagen, máx. 10 MB), contrato firmado (PDF), notas | — |

«Registrar venta» (confirma): stand → Vendido; lead creado en Vendido (origen `carga_admin`); reserva `vendido`; auditoría. Si un stand ya no está disponible, no se registra nada y se indica cuál.

### 3.6 Plantillas

Lista: nombre, tipo, versión, predeterminada, estado. Tipos: constancia, invitación por correo, invitación comercial, propuesta, contrato, nutrición.

| Botón | Acción |
|---|---|
| «Nueva plantilla» / «Duplicar» / «Archivar» | Gestión (layout `membrete` o `invitacion` para PDF; `07` §6) |
| «Editar contenido» | Editor por bloques: nombre*, asunto (solo correo), cuerpo*; «Insertar variable» (`07` §5); validador; vista previa que avisa si no cabe en una hoja; en contratos, interruptor «Bloqueado» por cláusula |
| «Vista previa» | PDF EXPOINCO con datos de ejemplo, colores y layout asignado por tipo (membrete o invitación comercial) |
| **«Publicar versión»** | **Aprueba la plantilla:** desde ese momento todos los ejecutivos pueden usarla sin pedir aprobación. Un contrato con alguna cláusula vacía no se publica |
| «Restaurar versión» / «Marcar como predeterminada» | Versión anterior / la usada por defecto |

**Tema y marca:** logo, color dorado (`#F5B301`) y oscuro (`#3A3A3A`), textos de encabezado y pie, «Vista previa» y «Publicar tema». Tipografías fijas. El HTML y CSS de los layouts viven en el repositorio.

### 3.7 Documentos

Lista: código, tipo, empresa, creado por, estado (generado, enviado, anulado), fecha; filtros por tipo, estado y ejecutivo. Ventana flotante: vista previa del PDF y datos usados; «Descargar», «Enviar por correo», «Anular», «Nuevo documento».

#### 3.7.1 Asistente «Nuevo documento» (administrador y ejecutivo)

Una sola ventana flotante. El ejecutivo ve solo empresas de su cartera. Se abre también desde la ventana de una empresa con la empresa ya elegida.

| Paso | Qué se elige |
|---|---|
| 1. Empresa | Empresa y contacto destinatario (por defecto el principal) |
| 2. Plantilla | Una plantilla **publicada** (constancia, propuesta, contrato, invitación comercial) |
| 3. Contenido y precio | Editar el texto de cualquier bloque no bloqueado. Si la plantilla lleva precio: stands (de la oportunidad de la empresa o elegidos, máx. 3, sin bloquearlos ni reservarlos), opción de compra por stand, **precio** y **descuento** (agregar o editar). El ejecutivo solo puede llegar al tope `discount.exec_max_pct`; sobre el tope, el sistema lo rechaza y lo aplica solo el administrador. La invitación comercial no pide stands |
| 4. Vista previa y acción | PDF con datos reales; aviso si no cabe en una hoja |

| Botón | Acción |
|---|---|
| «Descargar PDF» | Descarga directa |
| «Enviar por correo» | Habilitado solo si el contacto tiene correo registrado. Muestra destinatario y asunto para confirmar y **envía automáticamente desde el buzón central EMC** (n8n), con el PDF adjunto y Reply-To central. No se abre ningún programa de correo. Si no hay correo, el botón indica «Agrega un correo al contacto» y abre su edición |

### 3.8 Envíos y correo centralizado

| Pestaña | Contenido |
|---|---|
| Cola | Mensajes con estado, destinatario y fecha; «Cancelar envío» |
| Exclusión | Correos, dominios y teléfonos; «Agregar», «Quitar» (confirma) |
| Cuentas de envío | Correo, estado, tope diario, calentamiento; «Enviar correo de prueba» |
| Invitaciones | Estado de cola, lote, intervalo, ventana, límites, exclusión y acciones explícitas de reenvío. La invitación inicial se genera al confirmar importación admin o aprobar importación ejecutiva. |
| Respuestas entrantes | Bandeja de correos IMAP correlacionados con empresa/lead/ejecutivo; los no correlacionados quedan en revisión; «Resolver» y «Abrir empresa». |

**Invitación inicial:** se encola inmediatamente después de confirmar una importación del administrador o aprobar filas de una importación del ejecutivo, solo para empresas nuevas con correo válido y fuera de exclusión. Es texto plano, sin adjuntos. **Reenvío:** solo mediante acción explícita del administrador o ejecutivo autorizado, con control de exclusión, límites y auditoría. No existe un modo global automático/manual ni una espera de 24 horas para la invitación inicial. Al enviar con éxito, la empresa pasa a seguimiento «invitada».

### 3.9 Ejecutivos

Lista: nombre, correo, WhatsApp, estado, oportunidades abiertas, ventas, última conexión. Solo el administrador puede crear y editar cuentas o cambiar su estado. Ventana flotante con formulario y acciones: «Crear» (el administrador define correo y contraseña que entrega al ejecutivo), «Editar», «Bloquear/Desbloquear» (marca sus oportunidades para reasignar; confirma), «Desactivar» (confirma), «Restablecer contraseña» (nueva contraseña, visible una vez y utilizable inmediatamente), «Reasignar cartera» (equitativo o elegido), «Ver desempeño».
Formulario: nombre*, correo de acceso*, contraseña inicial* (se puede usar inmediatamente), cargo, WhatsApp* (E.164; a él se redirige al cliente), correo público informativo (no se usa como From ni Reply-To), experiencia, recibe asignaciones*, meta de ventas, estado*.

### 3.10 Chat y FAQ

El chat es **solo FAQ (sin IA)**: responde desde las preguntas frecuentes, ofrece «Déjanos tus datos» (formulario corto) y deriva al WhatsApp del ejecutivo. El panel gestiona las preguntas frecuentes, permite revisar las conversaciones para convertirlas en lead y configura la respuesta de respaldo y los límites del chat.

| Pestaña | Contenido |
|---|---|
| Preguntas frecuentes | Pregunta, respuesta, palabras clave, activa; «Nueva», «Editar», «Probar» |
| Conversaciones | Fecha, intención, derivada; transcripción; «Convertir en lead» |
| Configuración | Respuesta cuando no hay coincidencia en las preguntas frecuentes (`chat.config.mensaje_sin_ia`) y límites del chat: caracteres por mensaje, mensajes por IP y ventana |

### 3.11 Reportes

Ocupación (por estado, zona y tipo) · Ventas (monto, anticipos, por paquete, ejecutivo y rubro) · Seguimiento y embudo · Desempeño por ejecutivo (oportunidades, tiempo de primer contacto, ventas, meta) · Origen de leads. Filtros de fecha, ejecutivo, rubro y país; «Exportar CSV».

### 3.12 Configuración

Son **pocos ajustes esenciales** (los que cambian el negocio): moneda, precio base por m², beneficios básicos, forma de pago, vigencia, descuento máximo del ejecutivo, tiempo de bloqueo inicial, duración de negociación, aviso previo de negociación, horario y ventana operativa, topes de correo y textos legales. No es una lista enorme de parámetros.

| Sección | Campos |
|---|---|
| Empresa | Razón social*, NIT*, correo de envío*, contacto*, dirección*, teléfono, sitio web, logo, datos legales adicionales (campo y valor) |
| Reservas | Duración del bloqueo inicial (30 min), aviso de bloqueo (10 min antes), máximo de stands por solicitud (3), duración de negociación (obligatoria antes de producción), aviso de negociación (10 min antes), horas de alerta por lead sin contacto (4), días de alerta por inactividad (7) |
| Precios | Moneda ($us), precio base por m², beneficios básicos del stand, forma de pago, vigencia de propuestas, descuento máximo del ejecutivo (0%) |
| Horario | Zona horaria, días y horas laborales, ventana operativa |
| Evento | Nombre, fecha, lugar, meta de ocupación |
| Rubros | Crear, editar, ordenar, activar |
| Textos legales | Leyenda de la constancia, frase de baja de las invitaciones, aviso de datos |
| Usuarios | Administradores: crear, bloquear, desactivar |
| Respaldos | «Descargar respaldo» manual: empresas, contactos, oportunidades, reservas y ventas en Excel. Sin respaldos automáticos; los ejecutivos descargan su cartera desde «Mis reportes» |

### 3.13 Auditoría

Fecha, usuario, acción, entidad y detalle; filtros; «Exportar». Solo lectura.

### 3.14 Agentes IA (prototipo visual)

Permite ingresar experiencia comercial, rubro o especialidad, objetivo de ventas
e instrucciones para el agente; incluye un prompt de ejemplo cargable. «Generar
estrategia» muestra tres enfoques (prospección consultiva, negociación basada en
valor y cierre/seguimiento) y un plan por empresa. Por ahora el resultado usa
plantillas locales: no procesa ni utiliza el prompt y muestra el aviso de que la
generación con IA aún no está conectada. El contenido ingresado solo vive en la
pantalla y no se envía ni persiste; no hay proveedor de modelos ni backend.

---

## 4. Panel del Ejecutivo

Menú: Inicio · Empresas · Plano · Reservas y ventas · Documentos · Mis reportes · Agentes IA · Mi perfil. Optimizado para móvil.

### 4.1 Inicio

Tarjetas (oportunidades activas, nuevas sin contactar, propuestas enviadas, reservas, ventas, monto), progreso frente a la meta, «Hoy» (próximas acciones y vencidas) y alertas (lead sin primer contacto, inactividad, bloqueos por expirar).

### 4.2 Empresas (mi cartera)

Misma lista y filtros de seguimiento que 3.2, solo con empresas propias. Ventana flotante de la empresa con las mismas pestañas, sin campos administrativos. «Importar CSV» presenta archivo y vista previa, y envía la importación a aprobación administrativa; muestra estado pendiente/aprobada/rechazada y motivos por fila. Botones: «Agregar empresa», «Importar» (queda en su cartera), «Invitar» (selección con correo), «Marcar No contactar» (motivo), «Exportar». Con **Completar datos** el ejecutivo agrega los datos faltantes que el cliente no dio en el formulario. Si una empresa ya existe: «Posible duplicado enviado a revisión del administrador».

### 4.3 Plano y reservas

Plano interactivo; clic en un stand abre su ventana flotante (datos del cliente solo en stands propios). «Reservar para un cliente» (stand disponible y oportunidad propia). Lista de reservas y ventas: estado, stand, empresa, monto; «Abrir», «Liberar», «Registrar venta».

**«Registrar venta»** (ventana flotante): stand(s)* de la oportunidad; paquete por stand (opcional); monto total* (precio final de las líneas; editable con motivo); anticipo; moneda*; comprobante* si hay anticipo (PDF o imagen, máx. 10 MB); contrato firmado (PDF, puede subirse después); notas. «Confirmar venta»: Reservado → Vendido.

### 4.4 Documentos

Lista (código, tipo, empresa, estado, fecha) y «Nuevo documento» (asistente de 3.7.1, solo empresas de su cartera y plantillas publicadas). «Descargar PDF» y «Enviar por correo» sin aprobación del administrador.

### 4.5 Mis reportes y perfil

Reportes: ocupación general (lectura), mis oportunidades por etapa, mis ventas y mi progreso; «Exportar CSV» y «Descargar respaldo» (mi cartera en Excel). Perfil: nombre, foto, cargo, experiencia, WhatsApp (el cambio lo confirma el administrador), correo público; «Cambiar contraseña».

Notificaciones en la campana: nuevo lead asignado, stand bloqueado, bloqueo por expirar o expirado, reasignación, alerta de seguimiento.

La sección «Agentes IA» usa el mismo prototipo visual de §3.14, limitada a las
empresas de la cartera del ejecutivo.

### 4.6 Alcance funcional local del panel implementado

La versión local permite iniciar/cerrar sesión con correo y contraseña y entrar
directamente al panel; consultar, crear y editar empresas; importar empresas
desde CSV con plantilla, vista previa, detección de duplicados y confirmación;
exportar la cartera visible a CSV; ver oportunidades y actualizar su etapa;
registrar actividades con próxima acción; reservar un stand disponible para una
oportunidad propia; y consultar, vender o liberar las reservas de la cartera.
El panel de administrador añade edición del inventario y paquetes, transición
manual de estado con motivo, consulta del inventario completo, exportación de
reservas/ventas y registro de venta directa para una empresa existente.

La vista tablero y los filtros avanzados de cartera, la acción masiva «No
contactar», crear empresa dentro de venta directa, los reportes («Reportes» y «Mis reportes») y la foto de perfil están
disponibles en la interfaz local. La importación es solo CSV con plantilla. La
cartera tiene filtro por etapa y por
ejecutivo, rubro, país, origen, contacto y «No contactar», selección para
invitar/reasignar y pestaña de duplicados con vincular, mantener distintos,
fusionar o dejar en revisión. El perfil propio permite editar nombre visible,
cargo, experiencia, correo público, foto y cambiar contraseña; el WhatsApp lo
confirma el administrador. La venta directa admite comprobante y contrato
(PDF/imagen) cuando el almacenamiento (`docs/08`) está configurado; sin él, el
panel pide la referencia en texto. Las operaciones existentes siguen las
validaciones y permisos de la API.

El panel incluye las
secciones «Configuración» (§3.12: Empresa, Reservas, Precios, Horario, Evento,
Documentos, Textos legales, Rubros con crear/editar/ordenar/desactivar, Usuarios
y Respaldos) y «Auditoría» (§3.13: filtros por entidad y acción, exportación
CSV), más la campana de notificaciones de la barra superior (§2) con contador de
sin leer y marcado de leídas. El Inicio muestra la tarjeta «Avance de meta» y la
lista «Alertas del sistema» desde `/v1/admin/dashboard` y `/v1/exec/home`.

En el acceso se añadió «¿Olvidó su contraseña?» con el flujo neutro de §2. El
sitio público añadió los filtros de **zona** y **tipo** del plano (§1.1), la
**cuenta regresiva** del bloqueo y los datos completos del ejecutivo (nombre,
cargo, WhatsApp y correo) en la confirmación (§1.3), y el aviso «Este stand ya
no está disponible y se quitó de su solicitud» cuando el refresco del plano
detecta que un stand elegido cambió de estado.

Sigue fuera de la interfaz local únicamente la carga de archivos en la venta
**cuando no hay almacenamiento configurado**: el panel expone la acción y degrada
a la referencia en texto; el resto depende de definir las variables `S3_*` de
`docs/08`. La sección «Respaldos» de Configuración describe la descarga manual
de datos comerciales desde el panel; no depende de la tarea `daily` ni de R2.

**Fase 3 (documentos y envíos).** El administrador añade «Plantillas» (§3.6), con
creación de borradores, versionado, previsualización de PDF y publicación/aprobación;
los contratos con cláusulas vacías no se publican. Ambos paneles añaden la pestaña «Documentos»: lista
con filtros por tipo y estado, asistente «Nuevo documento» con los cuatro pasos de
§3.7.1, «Descargar PDF», «Enviar por correo» y «Anular» (solo administrador). El
panel del administrador añade «Envíos» (§3.8): cola con «Cancelar envío», lista de
exclusión, cuentas de envío (tope diario y «Enviar correo de prueba») e invitaciones
(lotes, intervalo, ventana, topes y exclusión). «Invitar» está en la lista de
empresas (selección) y en la ventana de la empresa. El asistente también se abre
desde la ventana de una empresa con la empresa ya elegida. El PDF se genera bajo
demanda: la subida a R2 sigue pendiente de `docs/08`. El asunto y el cuerpo del
correo de un documento salen del campo «Asunto» de la plantilla o, si está vacío,
del tipo de documento con su código y el nombre del evento.

La sección «Agentes IA» de ambos paneles está descrita en §3.14: el formulario y
las tres estrategias de referencia funcionan solo con plantillas locales; no
generan contenido con IA ni envían o guardan prompts.

**Negociación, venta e importaciones (19 de diciembre de 2026).** La ventana de
la reserva (§3.5 y §6.1) incluye «Iniciar negociación», «Confirmar reserva» y
«Extender negociación» (solo administrador, con motivo y nuevo vencimiento),
con inicio, vencimiento y tiempo restante; «Registrar venta» opera sobre la
reserva confirmada y «Liberar» sobre el bloqueo, la negociación y la reserva
confirmada. El asistente de importación presenta el CSV del ejecutivo a
aprobación (`submit`) y el administrador confirma con los tres modos de
asignación («Repartir por menor cartera activa», «Asignar a un ejecutivo» y
«Dejar sin asignar»). La bandeja de aprobación de §3.2.1 está disponible desde
«Empresas» → «Importaciones pendientes».

---


## 5. Anexo: plantillas de ejemplo

Variables permitidas: `07` §5. `contacto.saludo` es «Estimado/a {nombre}» o, si no hay nombre, «Estimados señores de {empresa}». Los textos comerciales y legales los carga el administrador.

### 5.1 Invitación (texto plano)

```
Asunto: Invitación a exponer en la Expo Inmobiliaria y Construcción EMC El Alto 2027

{{ contacto.saludo }}:

Nos dirigimos a {{ empresa.razon_social }} por su actividad en el rubro de {{ empresa.rubro }}.

EMC Producciones organiza la {{ evento.nombre }}, que se realizará en {{ evento.lugar }} en {{ evento.fecha }}. Contamos con stands interiores y espacios exteriores, con paquetes de distintos beneficios.

Plano y disponibilidad actual: {{ sitio.url }}

Su ejecutivo de cuentas: {{ ejecutivo.nombre }} · {{ ejecutivo.cargo }}
WhatsApp: {{ ejecutivo.whatsapp }} · Correo: {{ ejecutivo.correo }}

Cordialmente,
{{ remitente.razon_social }}
{{ remitente.direccion }}

Si no desea recibir más información, responda con la palabra NO ENVIAR.
```

### 5.2 Constancia de solicitud (PDF, automática)

```
CONSTANCIA DE SOLICITUD DE RESERVA
Código: {{ documento.codigo }}    Fecha y hora: {{ documento.fecha_emision }}
1. Empresa: {{ empresa.razon_social }} · Correo: {{ contacto.correo }} · WhatsApp: {{ contacto.whatsapp }}
2. Stand(s): [tabla: código | zona | tipo | área m² | paquete | valor referencial]
3. Validez del bloqueo: {{ bloqueo.minutos }} minutos, hasta {{ documento.validez_hasta }}
4. Ejecutivo asignado: {{ ejecutivo.nombre }} · {{ ejecutivo.cargo }} · {{ ejecutivo.whatsapp }} · {{ ejecutivo.correo }}
Esta solicitud está sujeta a validación y confirmación por parte del ejecutivo asignado; no constituye una venta confirmada.
```

### 5.3 Propuesta comercial (PDF)

```
Portada: logo · Propuesta de participación · {{ empresa.razon_social }} · {{ documento.fecha_emision }}
1. El evento: {{ evento.nombre }}, {{ evento.lugar }}, {{ evento.fecha }}
2. Stand(s): {{ stand.codigo }} · zona {{ stand.zona }} · {{ stand.tipo }} · {{ stand.area_m2 }} m²
3. Paquete {{ paquete.nombre }} (o stand con beneficios básicos): [lista de beneficios]
4. Inversión: [tabla: concepto | precio de lista | descuento | precio final] en {{ moneda }}
5. Condiciones: [bloque editable] Vigencia: {{ condiciones.vigencia }} · Forma de pago: {{ condiciones.pago }}
6. Contacto: {{ ejecutivo.nombre }} · {{ ejecutivo.whatsapp }} · {{ ejecutivo.correo }}
```

### 5.4 Contrato (PDF)

```
CONTRATO DE PARTICIPACIÓN COMO EXPOSITOR · {{ documento.codigo }}
[bloque editable «partes»] {{ remitente.razon_social }} (NIT {{ remitente.nit }}; {{ remitente.datos_legales }}) y {{ empresa.razon_social }} (NIT {{ empresa.nit }}); representante: texto que completa quien genera el documento
Objeto: stand(s) {{ stand.codigo }}, paquete {{ paquete.nombre }}, evento {{ evento.nombre }}
Precio y forma de pago: {{ total.final }} {{ moneda }}; {{ condiciones.pago }}
[bloques de cláusulas con locked = true: vigencia, obligaciones, cancelación y devoluciones, jurisdicción]
Firmas: espacios para ambas partes
```

Las cláusulas las carga el administrador en la plantilla; sin ellas no se publica el contrato.

### 5.5 Nutrición N1 (texto plano)

```
Asunto: Su stand fue liberado, ¿desea retomarlo?
{{ contacto.saludo }}: el bloqueo temporal del stand {{ stand.codigo }} venció y el espacio volvió a estar disponible. Si todavía le interesa, puede volver a seleccionarlo en {{ sitio.url }} o escribir a {{ ejecutivo.nombre }} ({{ ejecutivo.whatsapp }}).
```

### 5.6 Correo de confirmación (texto plano, con constancia adjunta)

```
Asunto: Recibimos su solicitud {{ documento.codigo }} — {{ evento.nombre }}
{{ contacto.saludo }}: registramos su solicitud; el detalle está en la constancia adjunta.
El bloqueo es válido por {{ bloqueo.minutos }} minutos. Su ejecutivo es {{ ejecutivo.nombre }} ({{ ejecutivo.whatsapp }}, {{ ejecutivo.correo }}) y se comunicará con usted.
Esta solicitud está sujeta a validación y no constituye una venta confirmada.
{{ remitente.razon_social }}
```

Es el único correo automático con PDF adjunto; las invitaciones nunca llevan adjuntos.

### 5.7 Invitación comercial (PDF de una hoja)

Layout `invitacion`. Paquetes, precios y precio por m² vienen de los datos. Bloques editables: `titulo_antes`, `titulo_despues`, `intro`, `seccion_paquetes`, `seccion_valor`, `valor_1/2/3_titulo` y `_texto`, `cta_titulo`, `cta_texto`; su contenido inicial es el texto de `templates/layouts/expoinco/invitacion.html.j2`.


## 6. Reglas adicionales de interfaz aprobadas en v1.5

### 6.1 Negociación con vencimiento

En la ventana del lead/reserva se muestra: estado, inicio de negociación, fecha y hora límite, tiempo restante y alertas. «Iniciar negociación» solo está disponible para el ejecutivo propietario mientras el bloqueo inicial esté vigente. La acción convierte el stand a Reservado y activa el plazo configurado. Cuando el cliente confirma formalmente, «Confirmar reserva» detiene el plazo de negociación y conserva el stand ocupado hasta venta o cancelación. El ejecutivo no puede extender el plazo. El administrador puede extenderlo con motivo obligatorio y el panel registra usuario, fecha, vencimiento anterior y nuevo vencimiento. Al expirar, la reserva se marca `expirada`, el stand queda Disponible y el lead permanece en CRM para seguimiento sin ese stand.

### 6.2 Bandeja de correo central

El administrador dispone de una bandeja de respuestas entrantes con remitente, asunto, empresa, ejecutivo asignado, fecha, estado de correlación y transcripción. Una respuesta correlacionada se muestra en la empresa y notifica al ejecutivo propietario. Los correos no correlacionados quedan en «Revisión administrativa». El correo público del ejecutivo es informativo y no recibe respuestas automáticamente.

### 6.3 Constancia de solicitud

El PDF incluye código y fecha, empresa y contacto, stand(s), zona y tipo, paquete seleccionado, precio aplicado por línea, moneda, total referencial, ejecutivo asignado y vencimiento. Los precios proceden de `price_snapshot`. La leyenda indica que el documento acredita una solicitud y un bloqueo temporal, no una venta ni un pago. El correo de confirmación contiene un enlace firmado y temporal para descargarlo; no adjunta el archivo.
