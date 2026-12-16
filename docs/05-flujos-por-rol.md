# Flujos por rol

## Plataforma Comercial EMC Expo El Alto 2027

Versión 1.5 · 16 de diciembre de 2026 · Pantallas: `03`. Flujos técnicos: `06`.

**[Usuario]** persona · **[Sistema]** API, Northflank Cron o n8n · **[Chat]** preguntas frecuentes · **Estado →** resultado.

---

## 1. Cliente potencial (sin cuenta)

### 1.1 Reservar stands

1. [Usuario] Explora el plano (3 estados) y abre la ventana flotante de un stand **Disponible**.
2. [Usuario] Elige por stand: stand con paquete básico, o un paquete (Oro, Platino, Diamante). Cada paquete es individual. Máximo 3 stands.
3. [Usuario] Presiona «Continuar solicitud»; el formulario flotante muestra los stands y paquetes elegidos. Completa empresa, correo, rubro, país y WhatsApp.
4. [Sistema] Valida Turnstile y límite de tasa. En una transacción: busca o crea la empresa, crea contacto y lead, conserva al ejecutivo propietario si la empresa ya existe o asigna uno por equidad, y bloquea los stands; si alguno ya no está disponible, revierte todo y responde 409.
   Stand → **Bloqueado temporal** (publicado como Reservado). Lead → **Nuevo**.
5. [Sistema] Muestra código, cuenta regresiva y ejecutivo.
6. [Usuario] Descarga la constancia y/o escribe al ejecutivo por WhatsApp.
7. [Sistema] n8n envía desde el correo de EMC la confirmación al cliente y el aviso al ejecutivo.
8. [Ejecutivo] Contacta y, si hay interés, ejecuta «Iniciar negociación» antes del vencimiento inicial. El stand pasa a **Reservado** y comienza el plazo de negociación configurado. Si no inicia negociación, el bloqueo expira automáticamente.

| Situación | Resultado |
|---|---|
| Otro cliente tomó el stand | «Ya no está disponible»; vuelve al plano actualizado |
| Cierra la página | El bloqueo sigue; la constancia se descarga con el código |
| El correo rebota | El ejecutivo lo marca inválido |

### 1.2 Botón de WhatsApp

1. [Usuario] Presiona el botón flotante y completa el formulario corto, incluida la consulta.
2. [Sistema] Valida y detecta duplicados; si la empresa ya pertenece a un ejecutivo, deriva a él y avisa al administrador; si no, asigna por equidad. Crea el lead (origen whatsapp). Lead → **Nuevo**.
3. [Sistema] Notifica al ejecutivo (panel y correo) con el mensaje del cliente.
4. [Sistema] Devuelve el enlace `wa.me` del ejecutivo con texto prellenado y código de referencia.
5. [Usuario] El navegador abre WhatsApp; si se bloquea, usa «Abrir WhatsApp».
6. [Ejecutivo] Continúa por WhatsApp y presiona «Contacté por WhatsApp».

### 1.3 Chat

1. [Usuario] Pregunta.
2. [Sistema] Responde solo desde preguntas frecuentes (sin IA); si no hay coincidencia, responde con el mensaje fijo «En este momento no puedo responder, déjanos tus datos y un ejecutivo te contactará».
3. [Sistema] Ofrece «Déjanos tus datos» (abre el formulario corto) y «Hablar con un ejecutivo» (WhatsApp).
4. [Usuario] Si hay interés, se abre el formulario corto; el envío sigue 1.1 o 1.2 y vincula el chat al lead. Si pide una persona, se redirige al WhatsApp de su ejecutivo.

### 1.4 Bloqueo expirado

1. [Sistema] El stand supera `hold_expires_at` y se muestra Disponible de inmediato.
2. [Sistema] Northflank Cron invoca `tick` cada minuto; la API persiste Disponible, marca la reserva expirada, escribe eventos/auditoría y notifica. El correo queda en cola si corresponde.
3. [Ejecutivo] Decide si recontacta; el lead sigue abierto.

---

## 2. Ejecutivo de ventas

### 2.1 Día típico

1. Entra a Inicio: alertas, acciones de hoy y leads nuevos.
2. Atiende primero las empresas en seguimiento **Nuevo** (primer contacto en ≤ 4 horas laborales) y registra la actividad.
3. En Empresas filtra por seguimiento (chips) y abre la ventana flotante de cada empresa para contactar, completar datos y programar la próxima acción.
4. Consulta el plano antes de ofrecer un stand.

### 2.2 Cartera e invitaciones

1. Agrega empresas individualmente o presenta un CSV con plantilla.
2. [Sistema] valida, normaliza y detecta duplicados; el CSV queda `pendiente_aprobacion`, sin crear cartera definitiva ni enviar correo.
3. [Administrador] aprueba o rechaza filas individualmente o en lote.
4. [Sistema] crea solo las empresas nuevas aprobadas en la cartera del ejecutivo remitente y encola invitación inicial de texto plano, sin adjuntos.
5. [Sistema] n8n envía desde el buzón central EMC. Seguimiento → **Invitada** al confirmarse el envío.

### 2.3 De la oportunidad a la venta

1. Abre la empresa → Seguimiento. Contacta y registra actividad. Etapa → **Contactado**; luego **Interesado**.
2. «Generar documento» (3.7.1): elige la plantilla publicada, edita contenido, ajusta precio y descuento (hasta el tope).
3. «Descargar PDF» o «Enviar por correo» (automático desde el correo de EMC, si la empresa tiene correo). No requiere aprobación. Etapa → **Propuesta enviada** (si es propuesta); luego **Negociación**.
4. **Durante la negociación** el panel muestra los stands que la empresa seleccionó desde la web (o los añadidos después), con su estado. El ejecutivo puede:
   - **Cambiar un stand** por otro **disponible**: el nuevo queda **Reservado** y el anterior **Disponible**. El paquete se conserva (no afecta el cambio de estados).
   - **Agregar un stand** disponible a la reserva: queda **Reservado**.
   - Un stand **vendido** no se puede cambiar; un stand bloqueado por otro cliente (30 min), reservado o vendido no se puede seleccionar.
5. Si hay interés: «Iniciar negociación» → stand **Reservado**, etapa **Negociación**, reserva con vencimiento configurado.
6. Si el cliente confirma formalmente antes del vencimiento: «Confirmar reserva» → reserva `reservado`, etapa **Reservado**; se detiene el vencimiento de negociación y el stand sigue ocupado hasta venta o cancelación.
7. Genera el contrato con una plantilla publicada y lo envía.
8. Cuando el cliente paga: «Registrar venta» (stands, paquete, monto, anticipo, comprobante, contrato). Stand → **Vendido**; etapa **Vendido**.

### 2.4 Reserva directa

En el plano, ventana del stand disponible → «Reservar para un cliente» → elige una oportunidad propia. La acción inicia directamente una negociación: stand → **Reservado**, reserva `en_negociacion`, vencimiento calculado con `negotiation.minutes`. Requiere que el plazo esté configurado. Cuando el cliente confirma formalmente, el ejecutivo pulsa «Confirmar reserva» y el plazo se detiene.

### 2.5 Vencimiento o cancelación de negociación

Si vence el plazo configurado mientras la reserva está `en_negociacion`, el sistema libera el stand, marca la reserva `expirada`, registra el evento y notifica al ejecutivo y administrador. Una reserva ya confirmada (`reservado`) no vence por ese temporizador. El lead y la empresa permanecen en CRM; no se descartan automáticamente. Si se cancela manualmente, se exige motivo y la reserva pasa a `cancelada`. Solo el administrador puede extender el plazo, con motivo y auditoría.

### 2.6 No contactar

«Marcar No contactar» con motivo → la empresa y su correo y teléfono entran a la lista de exclusión y se cancelan los envíos pendientes.

### 2.7 Alertas

Nuevo lead asignado (al instante) · lead sin primer contacto (4 h laborales) · stand por expirar (10 min antes del bloqueo inicial) · negociación por vencer (10 min antes) · bloqueo/negociación expirados · oportunidad o reserva sin actividad (> 7 días) · reasignación.

---

## 3. Administrador

### 3.1 Puesta en marcha

1. Datos de la empresa (razón social, NIT, datos legales) y cuenta de envío (correo SMTP, tope diario, calentamiento, credencial en n8n); correo de prueba. Verificar SPF, DKIM y DMARC.
2. Configuración: evento, moneda, precio base por m², beneficios básicos, forma de pago, vigencia, bloqueo, máximo de stands, horario, tope de descuento, modo de invitaciones y textos legales.
3. Plano e inventario: revisar los 52 stands (precio, `map_ref`); registrar vendidos con venta directa. Paquetes: Oro, Platino, Diamante.
4. Rubros; 4 ejecutivos con su WhatsApp.
5. Plantillas: ajustar tema, cargar cláusulas del contrato y **publicar** las plantillas (constancia, propuesta, contrato, invitación comercial, invitación por correo y N1).
6. Preguntas frecuentes del chat (sin IA).
7. Importar la base de 5 empresas, resolver duplicados y asignar.

### 3.2 Semana típica

Revisar Inicio y alertas · filtrar Empresas por seguimiento y reasignar si hace falta · resolver duplicados · revisar Envíos (cola, cuentas, exclusión) · revisar reportes · atender solicitudes de descuento sobre el tope generando el documento · cambiar o agregar stands de una oportunidad en negociación (mismas acciones que el ejecutivo, `04` §6.3).

### 3.3 Publicar una plantilla

1. Edita el contenido por bloques y revisa la vista previa.
2. «Publicar versión»: queda aprobada y todos los ejecutivos la usan sin pedir aprobación.
3. Para cambiarla: nueva versión; «Restaurar versión» si algo sale mal.

### 3.4 Gestionar un ejecutivo

Crear (el administrador define la contraseña inicial; se puede usar inmediatamente) · Bloquear (no ingresa; oportunidades abiertas marcadas para reasignar) · Desactivar · Reasignar cartera · Restablecer contraseña (la nueva contraseña funciona inmediatamente).

### 3.5 Duplicados

Abre el par → «Vincular», «Mantener como distintas», «Fusionar» o «Dejar en revisión» → [Sistema] aplica, audita y avisa al ejecutivo.

### 3.6 Cancelar una venta

«Cancelar venta» con motivo → stand **Disponible**, reserva `cancelada`, lead permanece en CRM; auditado.

### 3.7 Venta directa

1. Reservas y ventas → «Registrar venta directa».
2. Elige o crea la empresa (avisa de duplicados), los stands disponibles con su opción de compra y el ejecutivo que cerró.
3. Revisa el monto (sin sumar paquete y stand); anticipo, comprobante y contrato opcionales.
4. «Registrar venta» → stand **Vendido**, lead **Vendido**, reserva `vendido`, auditoría. Si un stand dejó de estar disponible, no se registra nada.

### 3.8 Administrar stands y paquetes

Edita stands (precio, zona, tipo, estado, inhabilitar) y paquetes (precio, beneficios, activo) en el panel; el sitio público se actualiza solo.

---

## 4. Etapas de seguimiento

```
Sin seguimiento → Invitada → Nuevo → Contactado → Interesado → Propuesta enviada → Negociación → Reservado → Vendido
                                 └────────────────── cualquier etapa ──────────────────► Descartado (con motivo)
Negociación → (vencimiento/cancelación) → permanece en CRM sin stand; la venta se confirma solo al pasar a Vendido
```

| Seguimiento | Stand asociado |
|---|---|
| Nuevo (desde formulario con stands) | Bloqueado temporal |
| Contactado / Interesado / … | Bloqueado temporal, o Disponible si expiró |
| Reservado | Reservado |
| Vendido | Vendido |
| Descartado | Disponible |

La venta directa crea el lead en **Vendido**; el stand pasa de Disponible a Vendido en una sola transacción y crea la reserva `vendido`.

## 5. Diagrama general

```mermaid
flowchart TD
    A[Cliente en el sitio] --> B{¿Cómo contacta?}
    B -->|Plano + formulario| C[POST /requests con stands]
    B -->|Botón WhatsApp| D[POST /requests sin stands]
    B -->|Chat| E[FAQ + dejar datos]
    E -->|Interés| D
    C --> F[Empresa, contacto, lead]
    D --> F
    F --> G[Asignación equitativa]
    G --> H{¿Con stands?}
    H -->|Sí| I[Bloqueo 30 min + constancia + correo por n8n]
    H -->|No| J[WhatsApp del ejecutivo]
    I --> K{¿Ejecutivo confirma?}
    K -->|Sí| L[Reservado → Vendido]
    K -->|No, expira| M[Disponible + N1]
```


## 6. Reglas complementarias v1.5

### 6.1 Respuestas de correo

Toda comunicación sale del buzón central `ventas@expoinmobiliariayconstruccion.com`, con el mismo buzón como `Reply-To`. Cuando el cliente responde, el sistema correlaciona el mensaje con la empresa y el lead, registra la actividad y notifica al ejecutivo propietario. Los mensajes no correlacionados quedan en revisión del administrador.

### 6.2 Constancia y correo de confirmación

La constancia PDF contiene código, fecha, empresa/contacto, stands, zona/tipo, paquete, precio aplicado, moneda, ejecutivo y vencimiento. La confirmación por correo incluye un enlace firmado temporal de descarga, no un adjunto. La invitación inicial es texto plano sin adjuntos; los documentos comerciales posteriores pueden llevar PDF adjunto cuando se envían desde el panel.

### 6.3 Asignación automática

La carga de cartera se calcula por número de empresas activas (`prospecto`, `en_gestion`, `cliente`) y no por leads. Se conserva el propietario existente. Las empresas descartadas no cuentan. El desempate es rotativo.
