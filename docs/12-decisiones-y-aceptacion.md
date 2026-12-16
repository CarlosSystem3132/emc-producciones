# Registro de decisiones y aceptación — EMC Expo El Alto 2027

**Versión:** 1.0 · **Fecha:** 16 de diciembre de 2026 · **Estado:** Aprobado por el propietario funcional

Este documento registra decisiones aprobadas que deben aplicarse de forma uniforme en `docs/01` a `docs/11`. En caso de contradicción histórica, prevalece esta línea base y la sección específica actualizada de cada documento.

## 1. Decisiones aprobadas

| ID | Tema | Decisión vinculante |
|---|---|---|
| DEC-01 | Plazo de negociación | Configurable por el administrador. Debe definirse antes de producción. |
| DEC-02 | Asignación de empresas | Ejecutivo activo con menor cantidad de empresas activas en cartera; desempate rotativo. |
| DEC-03 | Chat público | FAQ y derivación a WhatsApp/formulario; sin IA generativa ni agente humano en vivo. |
| DEC-04 | Constancia | Código/fecha, empresa/contacto, stand(s), paquete, precio aplicado, moneda, ejecutivo y vencimiento. |
| DEC-05 | Importación de cartera ejecutiva | CSV enviado por ejecutivo requiere aprobación administrativa antes de crear cartera definitiva o invitar. |
| DEC-06 | Correo | Buzón central EMC para From y Reply-To; respuestas entrantes se correlacionan y derivan al ejecutivo propietario. |
| DEC-07 | Negociaciones vencidas | Liberación automática del stand; lead y empresa permanecen en CRM. |
| DEC-08 | Avisos y extensiones | Aviso 10 minutos antes de vencimiento de negociación; extensión excepcional solo por administrador, con motivo y auditoría. |
| DEC-09 | Confirmación de reserva | Correo de texto plano con enlace firmado temporal a constancia; sin PDF adjunto. |
| DEC-10 | Invitación inicial | Texto plano, sin adjuntos; se encola tras importación administrativa confirmada o aprobación de filas ejecutivas nuevas. |
| DEC-11 | Importación administrativa | Puede distribuir equitativamente, asignar a un ejecutivo específico o dejar sin asignar. |
| DEC-12 | Scheduler | Northflank Cron dispara tick cada minuto y daily a las 08:00; no depender de proceso residente en Render Free. |

## 2. Reglas de asignación

Se cuentan empresas en estado `prospecto`, `en_gestion` o `cliente`. Se excluyen `descartada`. No se utiliza el número de leads como métrica de carga. Los candidatos deben estar activos, aceptar asignaciones y tener WhatsApp válido. Se conserva el propietario de una empresa existente. La asignación se serializa en base de datos para evitar carreras concurrentes. Sin candidatos, se deja sin propietario y se genera alerta crítica.

## 3. Reglas de reserva y negociación

1. El bloqueo inicial comienza al enviar el formulario público y dura 30 minutos por defecto (configurable).
2. Se notifica 10 minutos antes del vencimiento (minuto 20 cuando el bloqueo dura 30 minutos).
3. Antes de expirar, el ejecutivo propietario puede iniciar negociación. El stand pasa a `reservado`, el lead a `negociacion` y se fija un vencimiento basado en `negotiation.minutes`.
4. `negotiation.minutes` es obligatorio y no tiene valor productivo supuesto. Si no está configurado, el backend rechaza el inicio de negociación.
5. Se avisa 10 minutos antes del vencimiento. Al expirar, la reserva se marca `expirada`, el stand se libera y el lead permanece en CRM.
6. Solo administrador puede extender el plazo, con motivo, vencimiento nuevo y auditoría.

## 4. Flujo de importación

### Administrador

CSV → validación → deduplicación → vista previa → modo de asignación (menor cartera / ejecutivo específico / sin asignar) → confirmación → creación de filas nuevas → invitación inicial en cola si es elegible.

### Ejecutivo

CSV → validación → deduplicación → vista previa → `pendiente_aprobacion` → revisión administrativa por fila o lote → aprobación/rechazo → creación en cartera del remitente solo de filas nuevas aprobadas → invitación en cola.

Los duplicados nunca generan empresas ni invitaciones adicionales. No se cambia el propietario existente por importación.

## 5. Correo central

- Dirección central configurada: `ventas@expoinmobiliariayconstruccion.com`.
- Todo mensaje saliente usa esa dirección como `From` y `Reply-To`.
- SMTP e IMAP se configuran en n8n; la API no guarda contraseñas de correo.
- n8n recoge el mensaje entrante y lo entrega a la API; la API correlaciona por `Message-ID`, `In-Reply-To`, `References` y datos de contacto.
- Correo no correlacionado queda en revisión administrativa.

## 6. Escenarios de aceptación

| ID | Escenario | Resultado esperado |
|---|---|---|
| EMC-001 | Importar 5 empresas nuevas con ejecutivos elegibles | Distribución al ejecutivo con menor cartera activa; empate rotativo; auditoría de asignación. |
| EMC-002 | Ejecutivo carga CSV | Importación pendiente; no se crean empresas finales ni se envían correos. |
| EMC-003 | Administrador aprueba filas ejecutivas | Filas nuevas ingresan a cartera del remitente y se encolan invitaciones elegibles. |
| EMC-004 | CSV contiene duplicados | No crea duplicados ni envía invitación; conserva propietario actual. |
| EMC-005 | Dos visitantes solicitan simultáneamente el mismo stand | Una solicitud bloquea; la otra recibe conflicto; no hay reservas duplicadas. |
| EMC-006 | Bloqueo inicial llega a 30 minutos | Stand queda disponible; eventos y notificaciones se registran aunque n8n esté detenido. |
| EMC-007 | Ejecutivo inicia negociación antes del bloqueo inicial | Se detiene el reloj inicial, stand reservado y fecha límite de negociación configurada. |
| EMC-008 | Negociación llega a vencimiento | Aviso previo enviado una vez; al vencer, stand disponible y reserva expirada. |
| EMC-009 | Negociación expira | Lead y empresa permanecen en CRM y no se marcan descartados automáticamente. |
| EMC-010 | Generar constancia | Incluye empresa, stand, paquete, precio aplicado, moneda, ejecutivo y vencimiento. |
| EMC-011 | Enviar documento comercial | Sale desde buzón central; PDF adjunto; Reply-To central. |
| EMC-012 | Cliente responde un correo EMC | API correlaciona empresa/lead y notifica al ejecutivo propietario. |
| EMC-013 | Respuesta no correlacionable | Queda en bandeja de revisión administrativa; no se asigna por conjetura. |
| EMC-014 | n8n se detiene | Cron sigue liberando bloqueos y negociaciones; mensajes pendientes se envían al restablecer n8n. |
| EMC-015 | Render se encuentra dormido | Cron despierta API, reintenta y procesa vencimientos atrasados de forma idempotente. |
| EMC-016 | Chat sin coincidencia FAQ | Mensaje fijo y opciones de formulario/WhatsApp; no inventa respuesta. |
| EMC-017 | Ejecutivo intenta extender negociación | Acción denegada. |
| EMC-018 | Administrador extiende negociación | Motivo, fecha anterior/nueva y auditoría persistidos. |
| EMC-019 | Confirmación de solicitud por correo | Texto plano con enlace firmado temporal a constancia; no adjunta PDF. |
| EMC-020 | Cliente confirma una negociación antes de vencer | Reserva pasa a `reservado`, el temporizador se elimina y el stand sigue ocupado hasta venta o cancelación. |

## 7. Parámetros que requieren carga antes de producción

- Duración de negociación (`negotiation.minutes`): decisión comercial del administrador/Dirección.
- Aviso previo (`negotiation.warning_minutes`): 10 minutos por defecto.
- Tiempo de bloqueo inicial (`hold.minutes`): 30 minutos por defecto.
- Aviso previo del bloqueo (`hold.warning_minutes`): 10 minutos por defecto.
- Buzón central SMTP/IMAP, SPF, DKIM, DMARC y límites de envío.
- Ventana de operación, topes de correo y reglas de supresión.
