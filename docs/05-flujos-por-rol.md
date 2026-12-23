# Flujos por rol

## Plataforma Comercial EMC Expo El Alto 2027

Versión 1.6 · 23 de diciembre de 2026 · Pantallas: `03`. Flujos técnicos: `06`.

**[Empresa]** cliente potencial o cliente (empresa y cliente son lo mismo) · **[Ejecutivo]** ejecutivo de ventas · **[Admin]** administrador del panel · **[Sistema]** API, Northflank Cron o n8n · **[Chat]** preguntas frecuentes.

---

## 0. Estados y registros

Regla base: un estado describe la situación actual. Los correos y documentos **no son estados**: son registros de lo realizado para una empresa y pueden coexistir (por ejemplo: invitación + constancia + contrato).

### 0.1 Estado del stand

| Estado | Significado | Lo que ve el público |
|---|---|---|
| Disponible | Libre | Disponible |
| Bloqueado | Reserva web con cronómetro corriendo (30 min por defecto; el Admin lo configura) | Reservado |
| En negociación | El ejecutivo/admin inició la venta; el cronómetro se detuvo | Reservado |
| Reservado | La empresa confirmó la reserva; puede tener anticipo registrado | Reservado |
| Vendido | Venta registrada con pago completo | Vendido |

### 0.2 Estado de la empresa

| Estado | Significado |
|---|---|
| Nuevo | Recién registrada, sin primer contacto |
| En gestión | Con contacto o actividad registrada, hasta que se descarte |
| Descartado | Decisión manual de Ejecutivo/Admin con motivo; permanece en el CRM |

El origen (web, manual, CSV, WhatsApp) es un dato referencial; todas las asignaciones son equitativas y automáticas. Una empresa con ventas lo refleja en su lista de ventas, no en su estado.

### 0.3 Registro de correos y documentos

Cada empresa conserva el historial de correos y documentos generados: tipo, fecha, canal (descarga o correo), plantilla, versión y adjunto.

| Plantilla | Formato | Envío |
|---|---|---|
| Invitación | Texto plano, sin adjuntos | Automático a toda empresa nueva |
| Nutrición | Correo automático por inactividad | Automático (ver 5.3) |
| Constancia, propuesta, contrato, invitación comercial | PDF | Descarga o correo desde el panel; puede adjuntar comprobante |

### 0.4 Reserva y venta

La reserva y la venta no tienen estados propios. Su resultado (expiró, canceló, confirmó, vendió) queda como evento con fecha, actor y motivo. La venta guarda stands, paquete, precios, descuento, forma de pago (contado o anticipo), saldo calculado, comprobante y documentos.

---

## 1. Empresa (sin cuenta)

### 1.1 Reservar stands desde el sitio web

1. [Empresa] Explora el plano (3 estados) y abre la ventana flotante de un stand Disponible.
2. [Empresa] Elige por stand: paquete básico o un paquete (Oro, Platino, Diamante). Máximo 3 stands.
3. [Empresa] Presiona «Continuar solicitud» y completa empresa, correo, rubro, país y WhatsApp.
4. [Sistema] Valida Turnstile y límite de tasa. En una transacción: busca o crea la empresa, crea contacto, conserva al ejecutivo propietario o asigna uno por equidad, y bloquea los stands. Si alguno ya no está disponible, revierte todo y responde 409.
   Stand → **Bloqueado**. Empresa → **Nuevo** (si es nueva).
5. [Sistema] Muestra código, cuenta regresiva y ejecutivo.
6. [Empresa] Descarga la constancia y/o escribe al ejecutivo por WhatsApp.
7. [Sistema] n8n Envía desde el buzón corporativo la confirmación a la empresa y el aviso al ejecutivo.
8. [Ejecutivo] Contacta y, si hay interés, ejecuta «Iniciar negociación» antes del vencimiento. Stand → **En negociación** y el cronómetro se detiene. Si no inicia negociación, el bloqueo expira.

| Situación | Resultado |
|---|---|
| Otro cliente tomó el stand | «Ya no está disponible»; vuelve al plano actualizado |
| Cierra la página | El bloqueo sigue; la constancia se descarga con el código |
| El correo rebota | El ejecutivo lo marca inválido |

### 1.2 Botón de WhatsApp

1. [Empresa] Presiona el botón flotante y completa el formulario corto, incluida la consulta.
2. [Sistema] Valida y detecta duplicados; si la empresa ya tiene ejecutivo, deriva a él y avisa al Admin; si no, asigna por equidad. Registra origen whatsapp. Empresa → **Nuevo**.
3. [Sistema] Notifica al ejecutivo (panel y correo) con el mensaje.
4. [Sistema] Devuelve el enlace `wa.me` con texto prellenado y código de referencia.
5. [Empresa] El navegador abre WhatsApp; si se bloquea, usa «Abrir WhatsApp».
6. [Ejecutivo] Continúa por WhatsApp y presiona «Contacté por WhatsApp». Empresa → **En gestión**.

### 1.3 Chat

1. [Empresa] Pregunta.
2. [Sistema] Responde solo desde preguntas frecuentes (sin IA); sin coincidencia, responde con el mensaje fijo «En este momento no puedo responder, déjanos tus datos y un ejecutivo te contactará».
3. [Sistema] Ofrece «Déjanos tus datos» (formulario corto) y «Hablar con un ejecutivo» (WhatsApp).
4. [Empresa] El envío sigue 1.1 o 1.2 y vincula el chat a la empresa.

### 1.4 Bloqueo expirado

1. [Sistema] Al superar el vencimiento, el stand se muestra Disponible de inmediato.
2. [Sistema] Northflank Cron invoca `tick` cada minuto; la API persiste Disponible, registra el evento «expirada», audita y notifica.
3. [Ejecutivo] Decide si recontacta. La empresa permanece en el CRM y entra a la lógica de inactividad (5.3).

---

## 2. Ejecutivo de ventas

### 2.1 Día típico

1. Entra a Inicio: alertas, acciones de hoy y empresas nuevas.
2. Atiende primero las empresas **Nuevo** (primer contacto en ≤ 4 horas laborales) y registra la actividad.
3. En Empresas filtra por estado y abre la ficha para contactar, completar datos y programar la próxima acción.
4. Consulta el plano antes de ofrecer un stand.

### 2.2 Cartera e invitaciones

1. Agrega empresas individualmente o presenta un CSV con plantilla.
2. [Sistema] Valida, normaliza y detecta duplicados; el CSV queda `pendiente_aprobacion`, sin crear cartera ni enviar correo.
3. [Admin] Aprueba o rechaza filas individualmente o en lote.
4. [Sistema] Crea solo las empresas nuevas aprobadas en la cartera del ejecutivo remitente y encola la invitación de texto plano, sin adjuntos.
5. [Sistema] Envía desde el buzón corporativo y registra la invitación en el historial de la empresa.

### 2.3 De la oportunidad a la venta (ruta web)

1. Abre la empresa. Contacta y registra actividad. Empresa → **En gestión**.
2. «Generar documento»: elige una plantilla publicada, edita contenido, ajusta precio y descuento (hasta el tope definido por el Admin).
3. «Descargar PDF» o «Enviar por correo» (desde el buzón corporativo, si hay correo); puede adjuntar comprobante. No requiere aprobación. El documento queda registrado en la empresa.
4. «Iniciar negociación»: stand **En negociación**; el cronómetro se detiene.
5. Durante la negociación el panel muestra los stands de la empresa con su estado. El ejecutivo puede cambiar un stand por otro Disponible (el nuevo pasa a En negociación y el anterior a Disponible; el paquete se conserva) o agregar un stand Disponible. No se pueden seleccionar stands Bloqueados por otra empresa, Reservados o Vendidos.
6. Cuando la empresa confirma formalmente: «Confirmar reserva». Stand → **Reservado**.
7. Genera el contrato con una plantilla publicada, edita detalles, aplica el descuento permitido, y lo descarga o envía (con comprobante opcional).
8. «Registrar venta»: stands, paquete, precios, descuento, forma de pago (contado o anticipo), comprobante y contrato.
   - Pago al contado: Stand → **Vendido**.
   - Con anticipo: el stand permanece **Reservado**, con el detalle del anticipo y el saldo calculado; al registrar el pago final → **Vendido**.

### 2.4 Reserva directa desde el plano

En la ventana de un stand Disponible: «Reservar para un cliente» (empresa propia). Inicia directamente la negociación: Stand → **En negociación**. Requiere que el plazo esté configurado. Al confirmar la empresa: «Confirmar reserva» → Reservado.

### 2.5 Vencimiento o cancelación

- Si vence el bloqueo web (Bloqueado), el sistema libera el stand, registra el evento «expirada», y notifica al ejecutivo y al Admin.
- Una reserva en negociación o confirmada no vence por el cronómetro.
- La cancelación manual exige motivo: el stand vuelve a Disponible y queda el evento «cancelada».
- La empresa permanece en el CRM; no se descarta automáticamente.
- Solo el Admin puede extender el plazo, con motivo y auditoría.

### 2.6 No contactar

Marcar «No contactar» con motivo: la empresa, su correo y teléfono entran a la lista de exclusión y se cancelan los envíos pendientes, incluida la nutrición.

### 2.7 Alertas

Nueva empresa asignada (al instante) · sin primer contacto 4 h laborales · bloqueo por expirar (10 min antes) · negociación sin actividad · oportunidad sin actividad (reasignación según plazo configurado).

---

## 3. Administrador

### 3.1 Puesta en marcha

1. Datos de la empresa: razón social, NIT, datos legales.
2. Buzón corporativo: registra el remitente desde el panel (SMTP, tope diario, calentamiento, credencial en n8n), correo de prueba, SPF, DKIM y DMARC.
3. Configuración: evento, moneda, precio base por m², beneficios, forma de pago, vigencia, **tiempo de bloqueo (30 min por defecto)**, máximo de stands, horario, **tope de descuento**, modo de invitaciones, **plazo de inactividad y cantidad de correos de nutrición**, y textos legales.
4. Plano e inventario: revisar los 52 stands (precio, mapref), registrar vendidos por venta directa. Paquetes Oro, Platino, Diamante.
5. Rubros y 4 ejecutivos con su WhatsApp.
6. Plantillas: ajustar tema, cargar cláusulas y publicar (invitación, nutrición, constancia, propuesta, contrato, invitación comercial).
7. Preguntas frecuentes del chat.
8. Importar la base inicial de empresas, resolver duplicados y asignar. **[Confirmar la cifra: el original dice «5 empresas»]**

### 3.2 Semana típica

Revisar Inicio y alertas · filtrar Empresas por estado y reasignar si hace falta · resolver duplicados · revisar Envíos (cola, cuentas, exclusión) · revisar reportes · atender solicitudes de descuento sobre el tope generando el documento · cambiar o agregar stands en negociación (mismas acciones que el ejecutivo).

### 3.3 Publicar una plantilla

1. Edita por bloques y revisa la vista previa.
2. «Publicar versión»: queda aprobada y todos los ejecutivos la usan sin pedir aprobación.
3. Para cambiarla: nueva versión; «Restaurar versión» si algo sale mal.

### 3.4 Gestionar un ejecutivo

Crear (define contraseña inicial) · Bloquear (no ingresa; oportunidades abiertas marcadas para reasignar) · Desactivar · Reasignar cartera · Restablecer contraseña (funciona de inmediato).

### 3.5 Duplicados

Abre el par: Vincular, Mantener como distintas, Fusionar o Dejar en revisión. El sistema aplica, audita y avisa al ejecutivo.

### 3.6 Cancelar una venta

Con motivo: stand → Disponible, evento «cancelada» en el historial, la empresa permanece en el CRM. Auditado.

### 3.7 Venta directa (Admin o Ejecutivo)

1. Reservas y ventas → «Registrar venta directa».
2. Elige o crea la empresa (avisa de duplicados), los stands Disponibles con su paquete y el ejecutivo que cerró.
3. Registra datos, precios y descuento (hasta el tope), forma de pago (contado o anticipo), comprobante y genera los documentos.
4. «Registrar venta»: stand Disponible → **Vendido** en una sola transacción (o Reservado si hay anticipo), se registra la venta y auditoría. Si un stand dejó de estar Disponible, no se registra nada.

### 3.8 Administrar stands y paquetes

Edita stands (precio, zona, tipo, inhabilitar) y paquetes (precio, beneficios, activo). El sitio público se actualiza solo.

---

## 4. Transiciones

### 4.1 Stand

| Desde | Disparador | Actor | Hacia |
|---|---|---|---|
| Disponible | Reserva desde la web | Empresa | Bloqueado |
| Bloqueado | Expira el cronómetro | Sistema | Disponible |
| Bloqueado | «Iniciar negociación» | Ejecutivo/Admin | En negociación |
| Disponible | «Reservar para un cliente» | Ejecutivo/Admin | En negociación |
| En negociación | «Confirmar reserva» | Ejecutivo/Admin | Reservado |
| En negociación | Cancelación con motivo | Ejecutivo/Admin | Disponible |
| Reservado | Registrar anticipo | Ejecutivo/Admin | Reservado (con detalle y saldo) |
| Reservado | Registrar pago completo | Ejecutivo/Admin | Vendido |
| Reservado | Cancelación con motivo | Ejecutivo/Admin | Disponible |
| Disponible | Venta directa con pago completo | Ejecutivo/Admin | Vendido |
| Disponible | Venta directa con anticipo | Ejecutivo/Admin | Reservado |

### 4.2 Empresa

| Desde | Disparador | Hacia |
|---|---|---|
| (nueva) | Registro desde web, manual, CSV o WhatsApp | Nuevo |
| Nuevo | Primer contacto o actividad registrada | En gestión |
| Nuevo / En gestión | Decisión manual con motivo | Descartado |

---

## 5. Reglas complementarias

### 5.1 Respuestas de correo

Toda comunicación sale del buzón corporativo registrado por el Admin, que también es el Reply-To. Cuando la empresa responde, el sistema correlaciona el mensaje, registra la actividad y notifica al ejecutivo propietario. Los no correlacionados quedan en revisión del Admin.

### 5.2 Constancia y correo de confirmación

La constancia PDF contiene código, fecha, empresa/contacto, stands, zona/tipo, paquete, precio aplicado, moneda, ejecutivo y vencimiento. La confirmación por correo incluye un enlace firmado temporal de descarga, no un adjunto. La invitación inicial es de texto plano sin adjuntos; los documentos comerciales posteriores pueden llevar PDF adjunto cuando se envían desde el panel.

### 5.3 Nutrición por inactividad

- El sistema detecta inactividad en empresas **En gestión** que no continuaron la reserva o solo se interesaron.
- Envía automáticamente el correo de nutrición y lo registra en el historial de la empresa.
- El plazo de inactividad y la cantidad de correos los configura el Admin.
- Las empresas Descartadas no reciben nutrición. Las marcadas «No contactar» tampoco.
- No existe un estado adicional de nutrición.

### 5.4 Asignación automática

La carga se calcula por número de empresas activas (Nuevo y En gestión). Se conserva el propietario existente. Las Descartadas no cuentan. El desempate es rotativo.

---

## 6. Diagrama general

```mermaid
flowchart TD
  A[Empresa en el sitio] --> B{¿Cómo contacta?}
  B -->|Plano + formulario| C[Solicitud con stands]
  B -->|Botón WhatsApp| D[Solicitud sin stands]
  B -->|Chat| E[FAQ → dejar datos]
  E -->|Interés| D
  C --> F[Empresa, contacto, asignación equitativa]
  D --> F
  F --> G{¿Con stands?}
  G -->|Sí| H[Stand Bloqueado + constancia + correo]
  G -->|No| I[WhatsApp del ejecutivo]
  H --> J{¿Ejecutivo inicia negociación?}
  J -->|No, expira| K[Stand Disponible]
  J -->|Sí| L[Stand En negociación]
  L --> M{¿Empresa confirma?}
  M -->|Sí| N[Stand Reservado + contrato]
  M -->|Cancela| K
  N --> O{¿Pago?}
  O -->|Anticipo| N
  O -->|Pago completo| P[Stand Vendido]
  K --> Q[Empresa En gestión: nutrición por inactividad]
```
