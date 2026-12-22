# Objetivos y alcance

## Plataforma Comercial EMC · Expo Inmobiliaria y Construcción EMC El Alto 2027

**Cliente:** EMC Producciones · **Versión:** 1.5 · **Fecha:** 16 de diciembre de 2026

---

## 0. Mapa del paquete

| Archivo | Contenido |
|---|---|
| `README.md` | Índice |
| `AGENTS.md` | Reglas para la IA que desarrolla |
| `docs/01` | Alcance y datos de negocio |
| `docs/02` | Arquitectura, reparto API / n8n, bloqueo atómico |
| `docs/03` | Pantallas, campos y botones |
| `docs/04` | Modelo de datos, estados, permisos, API |
| `docs/05` | Flujos por rol |
| `docs/06` | Flujos automáticos, n8n (correo) y chat (FAQ) |
| `docs/07` | Diseño EXPOINCO, variables y bloques de plantillas |
| `docs/08` | Entornos y despliegue |
| `docs/09` | Stack definitivo y fases |
| `docs/10` | Versiones stack |
| `docs/11` | Guía de implementación local |

Si falta un dato de negocio, no se inventa: se pregunta.

---

## 1. Contexto

EMC Producciones organiza la **Expo Inmobiliaria y Construcción EMC El Alto 2027** (**21, 22 y 23 de abril de 2027**) y vende stands a urbanizaciones, inmobiliarias, constructoras, bancos, proveedores, fabricantes y distribuidores de maquinaria pesada, importadoras y emprendedores de Bolivia, Perú, Brasil y Argentina.

**Ya existe:** Código fuente de la página web reconstruido en Astro (Hostinger) con plano de 52 stands (cada uno con precio y beneficios básicos), tres paquetes (Oro, Platino, Diamante) con precio y beneficios, y botón flotante de WhatsApp. Base inicial de 5 empresas en Excel. Equipo: 1 administrador, 4 ejecutivos.

**No existe:** base de datos, panel, CRM, inventario real, reservas, automatización de correo, chat ni reportes.

## Problema principal

Todos los procesos comerciales se realizan manualmente:

- El administrador investiga, planifica y registra información.
- El administrador busca empresas y las registra en Excel.
- El administrador gestiona stands, precios y paquetes.
- El administrador organiza y distribuye la base de datos.
- El administrador responde consultas y deriva clientes.
- Los ejecutivos preparan documentos pdf manualmente para cada empresa.
- Los ejecutivos envían correos y WhatsApp manualmente.
- Los ejecutivos hacen seguimiento y crean propuestas manualmente.
- Los ejecutivos registran ventas manualmente.

## 2. Objetivos

1. Centralizar empresas, contactos, seguimiento e historial.
2. Controlar los 52 stands en tiempo real, con bloqueo temporal de 30 minutos.
3. Captar solicitudes web con un formulario corto y asignar ejecutivo de forma equitativa.
4. Generar constancias, propuestas, invitaciones comerciales y contratos desde plantillas aprobadas por el administrador, y enviarlos por el correo de EMC.
5. Enviar invitaciones iniciales de texto plano desde el buzón central EMC, al confirmar una importación válida o aprobar la cartera enviada por un ejecutivo.
6. Derivar al cliente al WhatsApp del ejecutivo (`wa.me`) y centralizar las respuestas de correo en el buzón EMC, identificando y notificando al ejecutivo propietario.
7. Atender consultas por chat con FAQ y derivación a WhatsApp; no incorpora IA generativa ni atención humana en vivo.
8. Dar al administrador control total.

| Indicador | Meta |
|---|---|
| Ocupación (reservado + vendido) | 52 de 52 antes del evento |
| Doble reserva de un stand | 0 |
| Primer contacto a un lead nuevo | ≤ 4 horas laborales |
| Oportunidades sin actividad > 7 días | Visibles con alerta |
| Invitaciones sin bloqueo del correo | 100% |

## 3. Alcance

**Incluido**

- Sitio público conectado a la API, **sin reconstruirlo**: plano, paquetes, formulario corto, chat y WhatsApp.
- Paneles de administrador y ejecutivo, **responsive** y con ventanas flotantes.
- Sección «Agentes IA» como prototipo visual en los paneles: captura temporal de contexto e instrucciones y muestra de ejemplo ilustrativa; sin generación real, envío ni guardado del prompt.
- Administración de stands y paquetes desde el panel; el sitio los lee de la API.
- CRM: empresas, contactos, seguimiento por etapas, importación CSV, detección de duplicados, aprobación administrativa de importaciones de ejecutivos y asignación por menor cartera activa.
- Reservas, negociaciones con vencimiento configurable, liberación automática y ventas directas del ejecutivo y administrador.
- Documentos PDF con diseño EXPOINCO; correo enviado por n8n desde el correo de EMC.
- Chat solo con preguntas frecuentes (sin IA), con «Déjanos tus datos» y derivación al WhatsApp del ejecutivo.
- Reportes con exportación CSV, alertas, auditoría y respaldos.

**Excluido**

Facturación electrónica, pasarela de pagos, firma digital, integración contable, publicidad pagada, app móvil, llamadas con IA, WhatsApp Cloud API, scraping y prospección asistida por IA, generación real por agentes de IA, proveedores de modelos y envío o persistencia de prompts, campañas segmentadas, seguimiento N2, resumen semanal, importación de Excel (solo CSV), comunicados, aprobación documento por documento, envío de documentos por WhatsApp, plantillas propias de ejecutivos, editor HTML/CSS de layouts y reportes en PDF. La liberación automática de bloqueos y negociaciones SÍ está incluida. El chat permanece limitado a preguntas frecuentes; la sección «Agentes IA» es únicamente un prototipo visual descrito en `docs/03`.

## 4. Datos de negocio

| Tema | Dato |
|---|---|
| Inventario | 52 stands: 36 interiores y 16 exteriores; 9 m² (3×3 m)|
| Precio | Cada stand tiene su precio; base $us 98/m² → $us 882; moneda y precios editables por el administrador |
| Beneficios básicos | Lista estándar que incluye todo stand (editable en Configuración) |
| Paquetes oficiales | Oro ($us 1.850), Platino ($us 2.500), Diamante ($us 3.800); los precios y textos iniciales se toman de la página existente. Cada paquete se aplica a un stand de 9 m² y **reemplaza su precio** (nunca se suman). Las áreas de 18/36 m² del texto anterior se normalizan a un stand de 9 m² conforme a esta regla. |
| Opciones del cliente | Stand con su paquete básico, o stand con un paquete (Oro, Platino o Diamante) |
| Estados en el sitio | Disponible, Reservado, Vendido |
| Estados en paneles | Disponible, Bloqueado temporal, Reservado, Vendido (+ Inhabilitado) |
| Bloqueo inicial | Inicia al enviar el formulario; 30 minutos (configurable); aviso al minuto 20; al iniciar negociación se detiene el plazo inicial |
| Negociación | Duración definida por el administrador; aviso 10 minutos antes del vencimiento; vencimiento libera automáticamente el stand. Extensión excepcional solo por administrador, con motivo y auditoría |
| Máximo por solicitud | 3 stands (configurable) |
| Formulario web | Empresa, correo, rubro, país y WhatsApp; el ejecutivo completa el resto |
| Roles | Administrador (uno o más), Ejecutivo (4); clientes sin cuenta |
| Reparto | Se asigna al ejecutivo activo con menor cantidad de empresas activas en cartera; desempate rotativo y reasignación administrativa |
| Cartera | Cada ejecutivo ve solo la suya; administrador ve todo |
| Plantillas | El administrador las edita y publica; publicada = aprobada y todos los ejecutivos la usan sin aprobación |
| Descuentos | El ejecutivo aplica hasta el tope configurado; sobre el tope, solo el administrador |
| Correo | Todo envío sale de `ventas@expoinmobiliariayconstruccion.com`; Reply-To también es el buzón central. Las respuestas se reciben por IMAP y se derivan al ejecutivo asignado; nunca se usa el correo personal del ejecutivo como remitente o Reply-To |
| Invitaciones | Invitación inicial en texto plano, sin adjuntos, encolada tras confirmar importación administrativa o aprobar filas de una importación ejecutiva; reenvío posterior solo por acción explícita autorizada |
| Datos legales | NIT y datos legales los registra el administrador |
| Evento | 21, 22 y 23 de abril de 2027 |

### Catálogo oficial inicial de la página

La semilla de desarrollo usa los 52 puestos del plano público, con códigos
`01`–`52` (`map_ref=slot-N`), área 9 m² y tarifa base $us 98/m². Los primeros
16 puestos del plano son exteriores y los 36 puestos centrales interiores. La
disponibilidad inicial conserva los seis puestos marcados como reservados en
el plano fuente: 03, 09, 25, 33, 41 y 50. El administrador puede editar esos
estados desde Inventario. Cada registro conserva también el rótulo de ubicación
original (accesos, laterales y filas) para mostrarlo en el sitio y editarlo en
el panel.

| Paquete | Precio oficial | Descripción oficial | Beneficios |
|---|---:|---|---|
| Oro | $us 1.850 | Presencia destacada en pabellón | Stand de 9 m² en ubicación preferencial; logo en material gráfico y redes oficiales; menciones durante el evento; 3 credenciales para expositores |
| Platino | $us 2.500 | Máxima visibilidad y ubicación estratégica en accesos principales | Stand individual de 9 m² en esquina o acceso norte; logo destacado en pórtico principal; entrevista y cobertura en medios aliados; 6 credenciales y pases VIP para clientes; espacio en el ciclo de conferencias |
| Diamante | $us 3.800 | Copatrocinio oficial con presencia en todas las plataformas y sedes | Stand individual de 9 m² en ubicación central; participación en la Rueda de Negocios VIP; 10 credenciales y pases ilimitados; presencia en las ediciones de Santa Cruz y Miami |

Los textos de áreas de 18 m² y 36 m² de la página previa se adaptaron a la regla
confirmada por el dueño: cada paquete es individual y se aplica a un solo stand
de 9 m². La semilla no reemplaza registros existentes ni cambios hechos desde
el panel.


## 5. Decisiones funcionales aprobadas — línea base 1.5

Estas reglas sustituyen cualquier texto anterior incompatible en el paquete. Son obligatorias para diseño, implementación y pruebas.

### 5.1 Asignación y cartera

- La asignación automática selecciona al ejecutivo activo que tenga la menor cantidad de **empresas activas** asignadas. No se cuentan leads ni actividades.
- Se consideran activas las empresas en `prospecto`, `en_gestion` o `cliente`; se excluyen las `descartada`.
- Solo participan ejecutivos activos, habilitados para recibir asignaciones y con WhatsApp válido. El desempate es rotativo y persistente para evitar sesgo. La asignación se serializa en PostgreSQL para evitar que dos solicitudes concurrentes elijan al mismo ejecutivo por una lectura obsoleta.
- Si la empresa ya tiene propietario, se conserva. Una solicitud pública o importación duplicada no transfiere su propiedad. Si no hay ejecutivos elegibles, se registra sin propietario y se genera alerta crítica para el administrador.

### 5.2 Importaciones

- El administrador puede importar CSV y, antes de confirmar, elegir: reparto equitativo por menor cartera activa, asignación a un ejecutivo específico o dejar sin asignar. La confirmación crea las empresas nuevas válidas y encola la invitación inicial de inmediato cuando exista correo válido y no haya exclusión.
- El ejecutivo puede cargar un CSV, pero el resultado queda en estado `pendiente_aprobacion`. No se crean empresas definitivas en la cartera ni se envían invitaciones mientras esté pendiente.
- El administrador puede aprobar o rechazar filas individualmente o en lote. Al aprobar una fila nueva, la empresa se crea en la cartera del ejecutivo que presentó el archivo y se encola la invitación si es elegible. Las filas duplicadas no generan una segunda empresa ni una invitación; las que pertenecen a otro ejecutivo conservan su propietario y se remiten a revisión cuando corresponda.
- La importación es exclusivamente CSV con plantilla fija.

### 5.3 Bloqueos y negociaciones

- El bloqueo inicial dura 30 minutos por defecto, configurable por el administrador. Al cumplirse 20 minutos se alerta al ejecutivo y al administrador; al vencer se libera automáticamente.
- Antes del vencimiento inicial, el ejecutivo asignado puede ejecutar «Iniciar negociación». El stand pasa a `reservado`, el lead a `negociacion` y se crea/actualiza la reserva con una fecha límite calculada con la duración configurada por el administrador. El contador inicial deja de aplicar.
- La duración de negociación debe configurarse antes de producción; no se inventa un valor productivo. Se alerta 10 minutos antes de su vencimiento. Al vencer, el stand vuelve automáticamente a `disponible` y la reserva pasa a `expirada`. El lead y la empresa permanecen en CRM y no se eliminan ni se descartan automáticamente.
- Solo el administrador puede extender una negociación, con motivo obligatorio, nuevo vencimiento y registro de auditoría. No hay extensiones automáticas ni reinicios indefinidos por el ejecutivo.

### 5.4 Correo centralizado e ingreso de respuestas

- El único remitente visible es `ventas@expoinmobiliariayconstruccion.com`. Todo mensaje saliente usa ese `From` y ese `Reply-To`.
- n8n envía por SMTP y recoge respuestas entrantes por IMAP; la API determina la empresa, el lead y el ejecutivo propietario usando identificadores de correo y correlación. n8n actúa como transporte y no decide asignaciones.
- Las respuestas se registran como actividad de correo entrante, generan notificación al ejecutivo asignado y quedan visibles para el administrador. Si no se puede correlacionar con seguridad, se envían a una bandeja de revisión administrativa; nunca se asignan por conjetura.

### 5.5 Constancias y documentos

- La constancia descargable contiene código, fecha, empresa y contacto, stand(s), zona/tipo, paquete, precio aplicado y moneda, ejecutivo responsable y vencimiento del bloqueo. Incluye una leyenda que aclara que no es venta ni comprobante de pago.
- Se conserva una instantánea de precios (`price_snapshot`) para que cambios futuros de tarifas no alteren constancias ni propuestas emitidas.
- El correo de confirmación de solicitud lleva un enlace seguro y temporal para descargar la constancia; no adjunta el PDF. La invitación inicial tampoco lleva adjuntos. Los documentos comerciales posteriores sí pueden adjuntar el PDF cuando el usuario pulsa «Enviar por correo».

### 5.6 Chat

El chat público solo consulta FAQ publicadas, ofrece el formulario «Déjanos tus datos» y deriva al WhatsApp correspondiente. No genera respuestas con modelos de IA ni simula atención humana.

### 5.7 Dimensiones de estado (corrección de estados unificados)

Los estados **no están unificados**: una empresa tiene **tres dimensiones independientes** que se muestran por separado en los paneles y no se influyen entre sí. Se derivan de sus fuentes únicas (sin duplicar estado persistido):

| Dimensión | Qué registra | Valores / forma | Se actualiza |
|---|---|---|---|
| **Informativo** | Qué documentos se generaron o enviaron para la empresa | Lista de badges: `invitacion`, `constancia`, `nutricion`, `invitacion_comercial`, `propuesta`, `contrato` (`docs/07`) | Automático: se enciende con ≥1 documento o envío de ese tipo (o `invited_at` para «Invitación») |
| **Venta** | El proceso comercial | `en_prospeccion`, `reservado`, `en_negociacion`, `vendido`, `descartado` | Automático, derivado del ciclo de vida de la reserva/stand |
| **Seguimiento** | Las interacciones dentro de la negociación | Línea de tiempo de `activities` (cantidad, tipo y fecha de la última) | Automático al ocurrir cada acción (incluida la venta) |

- **Estados informativos** = tipos de documento (`docs/07`). Si una empresa tiene invitación, constancia, contrato, etc., se muestra el badge correspondiente. Son automáticos; nadie los cambia a mano.
- **Estados de venta** = proceso de venta. **Reservado**: la empresa reservó el stand y se activó el bloqueo de 30 min. **En negociación**: se inició la negociación. **Vendido**: venta concretada. **Descartado**: se descartó la negociación. No alteran los informativos.
- **Estados de seguimiento** = actividades registradas (llamada, correo, reunión, WhatsApp, nota, sistema). Toda venta o documento deja su actividad.

Implementación: `backend/app/modules/companies/states.py` deriva las tres dimensiones (`compute_company_states`). La dimensión Venta se deriva de reservas + etapa del lead; el Informativo de documentos y envíos; el Seguimiento de `activities`. El ejecutivo de la oportunidad/reserva hereda el propietario de la empresa (E3) para que todas las vistas coincidan. Ver `docs/14` §5 para el detalle de la corrección.
