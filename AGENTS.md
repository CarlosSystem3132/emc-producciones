# AGENTS.md — Plataforma Comercial EMC Expo El Alto 2027

## Contexto del proyecto

Este proyecto pertenece a **EMC Producciones** y corresponde al desarrollo de
una plataforma web comercial para gestionar la captación, atención, seguimiento,
reserva y venta de stands y paquetes de la **Expo Inmobiliaria y Construcción
EMC El Alto 2027**.

El objetivo comercial es alcanzar el **100% de ocupación** de los stands
interiores y espacios exteriores destinados a maquinaria pesada.

## Estado actual del proyecto

El código fuente de la página web pública ya existe y fue reconstruido en Astro.

La página actual incluye:

- Información del evento.
- Plano de stands.
- Paquetes.
- Botón flotante de WhatsApp.
- Estructura visual ya implementada.

Por lo tanto, la IA **no debe reconstruir la página web ni generar un nuevo diseño**.


## Qué se construye

Plataforma para vender los 52 stands de la Expo EMC El Alto 2027 (21, 22 y 23 de abril de 2027): sitio público conectado a una API FastAPI con PostgreSQL; paneles de administrador y ejecutivo; inventario con bloqueo temporal; CRM con seguimiento por etapas; documentos PDF; correo e invitaciones por n8n; chat **solo con preguntas frecuentes (sin IA)**. El administrador es la única autoridad sobre los datos de negocio.

Despliegue: Hostinger (sitio y paneles), Render (API), Neon (base), Northflank (n8n), Cloudflare R2 (archivos). Ver `docs/08`.

## Qué debe hacer la IA

- Analizar el código Astro existente y reutilizar su estructura, diseño y componentes.
- No desarrollar con versiones Obsoletas de librerias, herramientas, etc.
- Mantener versiones compatibles en todo el proyecto.
- Agregar únicamente los módulos faltantes (conexión a la API, paneles, formularios, plano interactivo).
- Todo **responsive**; detalles y formularios en **ventanas flotantes**, sin cambiar de pantalla (`docs/03` §0).
- Mantener la compatibilidad con el diseño actual.
- Proponer los cambios antes de modificar archivos importantes.

## Orden de lectura

1. `AGENTS.md`.
2. `docs/01` (alcance y datos de negocio) y `docs/09` (stack y fases).
3. Según la tarea: `docs/02` a `docs/08`.

Siempre se leen `02` §1 y §3, `04` §1.8, §2, §5 y §6.6, y `06` §0.

## Reglas innegociables

1. **No inventes datos de negocio.** Precios, textos legales y plazos salen de los documentos o de Configuración. Si falta algo, pregunta antes de codificar.
2. **Lo excluido no se implementa** (`docs/01` §3). No agregues funcionalidades que los documentos no pidan.
3. **Sin IA operativa ni proveedores de modelos.** El chat sigue siendo solo preguntas frecuentes. La única excepción es la sección provisional «Agentes IA» de los paneles: prototipo visual de frontend, sin generación real, llamadas a servicios, persistencia de prompts ni funcionalidad de backend. Sus estrategias de ejemplo deben identificarse como contenido ilustrativo.
4. **La API decide; n8n transporta correo saliente y entrante. Northflank Cron dispara automatizaciones.** n8n transporta SMTP saliente (`dispatch_outbound`) e IMAP entrante (`ingest_inbound`) y notifica errores (`error_notify`). No contiene reglas comerciales ni accede directamente a la base. La API nunca abre SMTP/IMAP; las credenciales viven solo en n8n. Northflank Cron ejecuta `tick` cada minuto y `daily` a las 08:00 mediante endpoints internos autenticados. No dependas de un scheduler residente en Render Free. La API realiza expiraciones, asignaciones, correlación y auditoría. El remitente y Reply-To son siempre el buzón central EMC.
5. **Intocables:** bloqueo atómico, auditoría, permisos entre ejecutivos, lista de exclusión, respaldos.
6. **Precio:** cada paquete es individual (un stand); incluye el stand y reemplaza su precio; nunca se suman (`docs/04` §1.8).
7. **Estados del stand:** el sitio muestra 3 (Disponible, Reservado, Vendido); los paneles muestran todos (`docs/03` §0). El bloqueo inicial dura 30 min por defecto (aviso 10 min antes, normalmente al minuto 20); al iniciar negociación se aplica el plazo configurado, con aviso 10 min antes y liberación automática al vencer.
8. **Plantillas:** publicar una versión la aprueba; los ejecutivos usan las publicadas sin aprobación por documento. La importación de empresas es **solo CSV** (Excel excluido). Las importaciones de ejecutivos quedan pendientes de aprobación; el administrador puede aprobar/rechazar filas individuales o en lote. Las invitaciones se encolan solo tras confirmación administrativa o aprobación.
9. **Toda transición de estado de stand** escribe `stand_events` y `audit_log` en la misma transacción.
10. **Secretos solo en variables de entorno o credenciales cifradas del proveedor**; nunca en código, logs ni prompts.
11. **Textos de interfaz con claves de traducción**; idioma: español.
12. **Los PDF usan el diseño EXPOINCO** (`docs/07`, `templates/layouts/expoinco/`); no se rediseña sin aprobación.
13. **Una fase a la vez.**

## Forma de trabajo con el dueño

- Entrega **archivos completos y corregidos**, no parches parciales.
- Valida con las pruebas funcionales de la tarea antes de entregar.
- Comunica en términos técnicos y concretos. Si algo es ambiguo o contradictorio, detente y pregunta.
- Si una decisión cambia el comportamiento, actualiza el documento afectado (y `docs/06` si toca automatizaciones) en la misma entrega.

## Definición de terminado

- [ ] Código importable, limpio y sin funciones duplicadas.
- [ ] Pruebas funcionales en verde.
- [ ] Documentación actualizada.

## Reglas de código y estructura (innegociables)

- Estructura definida y clara.
- Nada de código duplicado, redundante ni innecesario.
- Código limpio; funciones reutilizables centralizadas.


## Decisiones obligatorias v1.5 (16-12-2026)

1. La asignación se calcula por cantidad de empresas activas (`prospecto`, `en_gestion`, `cliente`) por ejecutivo; `descartada` no cuenta. Se elige la cartera menor y el desempate es rotativo. Se conserva siempre el propietario existente salvo reasignación administrativa auditada.
2. El administrador puede importar CSV con reparto equitativo, ejecutivo específico o sin asignar. El ejecutivo solo puede presentar CSV a aprobación; ninguna fila se incorpora ni recibe invitación antes de la aprobación. El administrador aprueba/rechaza filas individualmente o en lote.
3. La invitación inicial se encola inmediatamente tras confirmar importación administrativa o aprobar filas ejecutivas nuevas elegibles. Es texto plano y sin adjuntos. No usar `invitations.mode` ni espera de 24 horas. Reenvíos posteriores requieren acción explícita.
4. «Iniciar negociación» detiene el bloqueo inicial, pone el stand en `reservado`, lead en `negociacion` y fija `negotiation_expires_at` usando `negotiation.minutes`. El administrador debe configurar ese parámetro antes de producción; si falta, no se permite iniciar. Aviso 10 minutos antes.
5. Al vencer una negociación no confirmada, liberar automáticamente el stand y marcar reserva `expirada`; conservar lead y empresa en CRM. Si el cliente confirma formalmente, la reserva pasa a `reservado` y deja de vencer por el temporizador de negociación. Solo administrador puede extender, con motivo y auditoría.
6. El scheduler crítico es Northflank Cron, no un bucle dentro de Render. `tick` cada minuto y `daily` 08:00 llaman a FastAPI con `X-Internal-Key`; las operaciones deben ser idempotentes.
7. Correo saliente: `From` y `Reply-To` = `ventas@expoinmobiliariayconstruccion.com`. Correo entrante: n8n IMAP transporta a API; la API correlaciona y deriva al ejecutivo. Mensajes ambiguos quedan en revisión administrativa.
8. La constancia muestra empresa, stand, paquete, precio aplicado, moneda, ejecutivo y vencimiento. El correo de confirmación contiene enlace temporal firmado, no PDF adjunto. Los documentos comerciales posteriores pueden adjuntarse.
9. El chat público solo FAQ, formulario y WhatsApp; no IA generativa.
10. No modificar los layouts EXPOINCO ni los datos comerciales originales sin aprobación expresa.
