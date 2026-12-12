# Objetivos y alcance

## Plataforma Comercial EMC · Expo Inmobiliaria y Construcción EMC El Alto 2027

**Cliente:** EMC Producciones · **Versión:** 1.4 · **Fecha:** 3 de diciembre de 2026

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
5. Enviar invitaciones de texto plano, automáticas o manuales según configuración.
6. Derivar al cliente al WhatsApp del ejecutivo (`wa.me`).
7. Atender consultas 24/7 por chat (solo preguntas frecuentes + dejar datos y derivar a WhatsApp).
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
- CRM: empresas, contactos, seguimiento por etapas, importación de CSV (plantilla), duplicados, asignación equitativa.
- Reservas, ventas y venta directa del ejecutivos y administrador.
- Documentos PDF con diseño EXPOINCO; correo enviado por n8n desde el correo de EMC.
- Chat solo con preguntas frecuentes (sin IA), con «Déjanos tus datos» y derivación al WhatsApp del ejecutivo.
- Reportes con exportación CSV, alertas, auditoría y respaldos.

**Excluido**

Facturación electrónica, pasarela de pagos, firma digital, integración contable, publicidad pagada, app móvil, llamadas con IA, WhatsApp Cloud API, scraping y prospección asistida por IA, generación real por agentes de IA, proveedores de modelos y envío o persistencia de prompts, campañas segmentadas, seguimiento N2, resumen semanal, importación de Excel (solo CSV), comunicados, aprobación documento por documento, envío de documentos por WhatsApp, plantillas propias de ejecutivos, editor HTML/CSS de layouts, reportes en PDF, liberación automática de reservas. El chat permanece limitado a preguntas frecuentes; la sección «Agentes IA» es únicamente un prototipo visual descrito en `docs/03`.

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
| Bloqueo | Inicia al enviar el formulario; 30 minutos (configurable); al pasar a Reservado se detiene |
| Máximo por solicitud | 3 stands (configurable) |
| Formulario web | Empresa, correo, rubro, país y WhatsApp; el ejecutivo completa el resto |
| Roles | Administrador (uno o más), Ejecutivo (4); clientes sin cuenta |
| Reparto | Equidad numérica entre ejecutivos activos; el administrador reasigna |
| Cartera | Cada ejecutivo ve solo la suya; administrador ve todo |
| Plantillas | El administrador las edita y publica; publicada = aprobada y todos los ejecutivos la usan sin aprobación |
| Descuentos | El ejecutivo aplica hasta el tope configurado; sobre el tope, solo el administrador |
| Correo | Todo envío sale del correo de EMC (SMTP de Hostinger) por n8n; nunca se abre el correo del ejecutivo |
| Invitaciones | Texto plano, sin adjuntos; automáticas o manuales según Configuración |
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
