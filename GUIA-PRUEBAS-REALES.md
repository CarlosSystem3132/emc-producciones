# Guía de prueba local con correo y servicios reales

Guía independiente para probar la plataforma desde el equipo local usando una
cuenta SMTP y, opcionalmente, una API de IA real. La aplicación, la base de datos
y n8n siguen siendo locales: esta guía no despliega nada ni configura producción.

> **Control del envío:** al completar los pasos SMTP, n8n podrá enviar correos
> fuera del equipo. Empieza con una dirección que controles y una sola prueba.
> No uses listas de clientes ni envíes invitaciones comerciales durante esta
> comprobación.

## 1. Límites de seguridad y preparación

- La base de desarrollo local de Compose se llama `emc_local` (servicio `db`,
  puerto `5432`). La base `emc_test` (servicio `test-db`, puerto `55432`) es
  exclusivamente para pruebas automatizadas: sus pruebas vacían tablas.
- La API no abre conexiones SMTP. Solo n8n envía correo. La contraseña SMTP se
  guarda como credencial dentro de n8n, nunca en la API, en `frontend/.env`, ni
  en el repositorio.
- Las claves de IA son secretos del backend. Se guardan en el `.env` raíz que
  consume Docker Compose, no en el `.env` del frontend ni en una variable
  `PUBLIC_*`.
- La política del proyecto prohíbe enviar datos reales de clientes a proveedores
  gratuitos de IA. Prueba el chat con preguntas sintéticas y sin nombres,
  correos, teléfonos, documentos ni datos de empresas reales.
- No pegues claves ni contraseñas en tickets, capturas, chats o logs. Los
  archivos `.env` y los datos de n8n están ignorados por Git; conserva esa
  protección.

Antes de comenzar, ten a mano Docker Desktop, acceso de administrador al panel
local, una dirección de correo de prueba que controles y, si probarás el chat,
una clave de al menos un proveedor de IA.

## 2. Levantar y revisar el entorno local

Abre PowerShell en la raíz del repositorio. Comprueba Docker y levanta los
servicios:

```powershell
docker version
docker compose up -d --build db mailpit api n8n
docker compose ps
```

Si aún no existe `frontend/.env`, créalo desde la plantilla y arranca Astro:

```powershell
if (-not (Test-Path frontend/.env)) {
  Copy-Item frontend/.env.example frontend/.env
}
Set-Location frontend
npm install
npm run dev
```

Deja esa terminal abierta. Entra en:

| Servicio | Dirección |
|---|---|
| Sitio y panel local | `http://localhost:4321` |
| Panel de administración | `http://localhost:4321/panel/` |
| API | `http://localhost:8000/health` |
| n8n | `http://localhost:5678` |
| Mailpit, captura local de correo | `http://localhost:8025` |

El entorno local existente usa el propietario `n8n@local.test`. Si necesitas
recuperar su contraseña, consulta el archivo ignorado `.local-n8n.env` en la raíz;
no la guardes en este documento. La contraseña del administrador de la semilla
se configura con `LOCAL_ADMIN_PASSWORD` en `.env` o `.local-seed.env`. Si la
semilla no se ha ejecutado, consulta `docs/08` §5 para sembrar las cuentas y el
catálogo oficial local.

Verifica que la API esté viva:

```powershell
Invoke-RestMethod http://localhost:8000/health
Invoke-RestMethod http://localhost:8000/ready
```

`/ready` debe responder correctamente después de que la base haya iniciado y
las migraciones hayan terminado.

## 3. Configurar las claves de IA (opcional)

Elige primero un solo proveedor para simplificar el diagnóstico. Crea una clave
en el portal del proveedor y cópiala directamente al archivo `.env` de la raíz:

| Variable del proyecto | Dónde crearla |
|---|---|
| `GEMINI_API_KEY` | [Google AI Studio](https://aistudio.google.com/) → API keys. Guía oficial: [Gemini API quickstart](https://ai.google.dev/gemini-api/docs/quickstart). |
| `GROQ_API_KEY` | [Groq Console](https://console.groq.com/keys) → crea una clave. Guía: [Groq Quickstart](https://console.groq.com/docs/quickstart). |
| `OPENROUTER_API_KEY` | En OpenRouter crea una clave desde el área de API Keys; asigna límites de gasto y vencimiento que te sirvan. [Documentación oficial de claves](https://openrouter.ai/docs/api/api-reference/api-keys/create-keys). |

En la raíz, si `.env` todavía no existe, créalo sin sobrescribir uno existente:

```powershell
if (-not (Test-Path .env)) {
  Copy-Item .env.example .env
}
notepad .env
```

Conserva los valores locales que ya tengas y reemplaza únicamente la línea del
proveedor elegido, por ejemplo `GEMINI_API_KEY=...`. No escribas comillas salvo
que el proveedor indique que son parte de la clave. Deja las otras claves
vacías. Guarda el archivo y vuelve a crear solo el contenedor de la API para
que Docker inyecte el secreto:

```powershell
docker compose up -d --force-recreate api
```

Comprueba si Compose está pasando claves sin imprimir su contenido:

```powershell
docker compose exec api python -c "import os; ks=('GEMINI_API_KEY','GROQ_API_KEY','OPENROUTER_API_KEY'); print({k: bool(os.getenv(k)) for k in ks})"
```

Entra en el panel como administrador y abre **Chat y FAQ → Proveedores de IA**:

1. Activa el proveedor cuya clave agregaste.
2. Introduce el identificador del modelo en el formato propio del proveedor.
   El backend ya añade el prefijo del proveedor; **no** escribas `gemini/`,
   `groq/` ni `openrouter/` delante. Identificadores que se comprobaron en los
   catálogos el 8 de diciembre de 2026:

   | Proveedor | Valor en «Modelo del chat» |
   |---|---|
   | Gemini | `gemini-3.8-flash` |
   | Groq | `openai/gpt-oss-120b` |
   | OpenRouter | `google/gemini-3.8-flash` |

   Groq y OpenRouter pueden tener un identificador con `/` dentro del campo:
   conserva esa parte porque identifica el modelo en su catálogo. Estos valores
   pueden cambiar; si dejan de funcionar, consulta el catálogo oficial del
   proveedor y copia el `id` exacto.
3. Define la prioridad si tienes más de un proveedor activo.
4. Pulsa **Probar conexión** y luego **Guardar proveedores**.
5. Activa el asistente en la configuración general y guarda los cambios.
6. Prueba el chat público con una pregunta general y datos inventados.

La interfaz debe indicar que la clave está cargada. No muestra ni almacena la
clave en el panel: se conserva como variable de entorno de la API. Si luego
cambias una clave en `.env`, vuelve a recrear el contenedor `api`.

## 4. Obtener una cuenta SMTP de Hostinger

Usa un buzón del dominio de EMC o un buzón de prueba autorizado. No uses la
contraseña de acceso a Hostinger: se necesita la contraseña del buzón.

1. Entra al panel de Hostinger y abre **Emails → Administrar/Manage → Mailboxes**
   (el nombre puede variar según el plan).
2. Crea un buzón dedicado a las pruebas si tu plan lo permite, por ejemplo
   `pruebas@tudominio.com`, y establece una contraseña única. Guarda esa
   contraseña en un gestor de contraseñas.
3. En **Connect Apps & Devices / Conectar aplicaciones y dispositivos**, copia
   los valores SMTP que Hostinger muestra para ese dominio y plan.
4. La configuración documentada por Hostinger es `smtp.hostinger.com`, puerto
   `465` con SSL/TLS, o `587` con STARTTLS. El usuario suele ser el correo
   completo del buzón. Confirma los valores en tu propio panel: pueden depender
   del servicio contratado.
5. El remitente (`From`) debe corresponder a la dirección autenticada. Si
   aparece un rechazo de remitente o relay, comprueba esa coincidencia.
6. Verifica los registros de correo del dominio (MX, SPF y DKIM); configura
   DMARC según la política que EMC decida para el dominio.
7. Inicia sesión en Webmail y envía un mensaje manual a tu dirección de control
   para confirmar que el buzón está activo.

Referencias oficiales: [crear buzones de Hostinger](https://www.hostinger.com/support/1583217-how-to-create-and-manage-mailboxes-for-hostinger-email/), [ver la configuración SMTP](https://www.hostinger.com/support/1575756-how-to-get-email-account-configuration-details-for-hostinger-email/), [solucionar errores SMTP](https://www.hostinger.com/support/how-to-fix-smtp-email-sending-errors-on-hostinger/), [configurar DNS de correo](https://www.hostinger.com/support/8671319-set-up-a-domain-for-hostinger-email-manually/).

## 5. Configurar SMTP en n8n local

La instancia local ya incluye los workflows `dispatch_outbound`, `tick` y
`error_notify`, y normalmente tiene la credencial `EMC SMTP` apuntando a
Mailpit. Cambia esa credencial para la prueba real; así el entorno local sigue
usando la API y la base locales, pero el envío puntual sale por Hostinger.

1. Abre `http://localhost:5678` e inicia sesión con el usuario local.
2. En n8n abre **Credentials / Credenciales** y localiza `EMC SMTP`.
3. Edita esa credencial y configura:

   | Campo n8n | Valor para Hostinger |
   |---|---|
   | User | Dirección completa del buzón SMTP |
   | Password | Contraseña de ese buzón |
   | Host | `smtp.hostinger.com` (confirma el panel de Hostinger) |
   | Port | `465` |
   | SSL/TLS | Activado |

   Si el panel de Hostinger indica puerto `587`, selecciona `587`, desactiva
   SSL/TLS implícito y permite STARTTLS. La guía oficial de n8n detalla esta
   diferencia para la credencial Send Email: [SMTP en n8n](https://docs.n8n.io/integrations/builtin/credentials/send-email/).
4. Guarda y verifica en `dispatch_outbound` que **los dos nodos Send Email**
   (mensaje con adjunto y sin adjunto) tengan seleccionada la credencial
   `EMC SMTP`. Si la recreaste con otro nombre o n8n generó otra credencial,
   selecciónala expresamente en ambos nodos.
5. Comprueba que `dispatch_outbound`, `tick` y `error_notify` estén activos.
   No vuelvas a importar los JSON si esos workflows ya existen: duplicarlos
   puede crear ejecuciones repetidas.

Los JSON versionados están en `n8n/workflows/`. Si debes importar uno en una
instancia vacía, usa **Workflows → Import from File**. [n8n explica la
importación/exportación de workflows](https://docs.n8n.io/workflows/export-import/).
Las credenciales y claves se configuran por separado en n8n y no deben añadirse
a esos JSON.

En local, n8n debe conservar `API_BASE_URL=http://api:8000` y el mismo
`INTERNAL_API_KEY` que la API. `N8N_WEBHOOK_SECRET` de la API también debe
coincidir con la credencial de webhook usada por n8n. Estos valores ya se
inyectan desde el `.env` raíz de Compose; no los cambies para configurar SMTP.

## 6. Preparar la cuenta remitente para el envío real

La semilla crea el remitente ficticio `emc@local.test`, apropiado para Mailpit.
El botón **Enviar correo de prueba** del panel en **Envíos → Cuentas** manda el
correo a la dirección que aparece en la propia cuenta remitente.

**Limitación actual del panel:** permite ajustar el límite diario y enviar una
prueba, pero no editar la dirección del remitente. Para la prueba local, cambia
esa dirección con SQL contra `emc_local` y restáurala al terminar. Antes,
registra el `id` y los valores originales:

```powershell
docker compose exec db psql -U emc -d emc_local -c "SELECT id,email,status,n8n_credential FROM sender_accounts ORDER BY id;"
```

Actualiza solo la fila remitente local que vayas a probar, sustituyendo el
correo y el ID. Mantén `n8n_credential` exactamente como el nombre de la
credencial elegida en n8n:

```powershell
docker compose exec db psql -U emc -d emc_local -c "UPDATE sender_accounts SET email='BUZON-PRUEBA@TU-DOMINIO.COM', n8n_credential='EMC SMTP' WHERE id=ID_LOCAL RETURNING id,email,status,n8n_credential;"
```

Esta excepción es solo para la base local `emc_local`. No ejecutes ese comando
contra Neon ni producción. El cambio directo en SQL no pasa por la auditoría de
la aplicación; evita usarlo como procedimiento operativo o editar otras
columnas/tablas.

## 7. Enviar una prueba real controlada

1. Confirma que solo hay un buzón remitente activo y que `EMC SMTP` usa las
   credenciales de Hostinger.
2. En **Envíos → Cuentas**, pulsa **Enviar correo de prueba** una sola vez.
   El destinatario es el correo actual de esa cuenta remitente; por eso el paso
   anterior debe apuntar a un buzón de prueba que controles.
3. En **Envíos / Cola**, revisa que el mensaje pase a `enviado` y que no queden
   reintentos pendientes. En n8n, abre **Executions** y confirma que la
   ejecución de `dispatch_outbound` terminó correctamente.
4. Revisa la bandeja de entrada y spam del destinatario. Confirma remitente,
   asunto, texto y enlaces antes de considerar aprobado el envío.
5. Para probar un flujo completo de formulario, haz una sola solicitud con
   datos de prueba y un correo receptor tuyo. No uses los datos personales de
   una empresa real. Comprueba el registro desde el panel y la llegada del
   mensaje; luego cancela cualquier otro envío de prueba que haya quedado en
   cola.

La guía de entornos del proyecto registra que una solicitud local sin selección
de stands llegó a Mailpit. La prueba SMTP de esta sección verifica el salto real
de n8n a Hostinger, que Mailpit no puede comprobar.

## 8. Revertir la configuración de prueba

Al terminar la prueba, vuelve a aislar el entorno local:

1. En n8n, edita `EMC SMTP` y restaura Mailpit: host `mailpit`, puerto `1025`,
   SSL/TLS desactivado y sin autenticación.
2. Restaura en `sender_accounts` el correo original que registraste. Para la
   semilla local habitual:

   ```powershell
   docker compose exec db psql -U emc -d emc_local -c "UPDATE sender_accounts SET email='emc@local.test', n8n_credential='EMC SMTP' WHERE id=ID_LOCAL RETURNING id,email,n8n_credential;"
   ```

3. Elimina de la cola los mensajes de prueba que no deban salir; no borres la
   base ni ejecutes pruebas automatizadas sobre `emc_local`.
4. Si ya no usarás IA, vacía las variables de claves en el `.env` raíz y recrea
   la API. También puedes revocar las claves desde las consolas del proveedor.
5. Cuando no necesites más la cuenta SMTP de prueba, desactívala o cambia su
   contraseña en Hostinger.

## 9. Diagnóstico rápido

| Síntoma | Comprobación |
|---|---|
| El panel indica **Sin clave** | La variable está en el `.env` raíz, tiene el nombre correcto y `api` se recreó después de guardarla. No la agregues a `frontend/.env`. |
| El proveedor IA rechaza la conexión | Revisa que la clave esté activa en su consola, el modelo configurado exista actualmente y el proveedor tenga acceso/cuota disponible. Mira el mensaje de error sin copiar secretos. |
| Gemini devuelve 429 o «quota exceeded» | La clave llegó al proveedor, pero su proyecto agotó la cuota disponible. Revisa el uso, límites y facturación de Gemini API; cambiar el nombre del modelo no repone la cuota. |
| OpenRouter devuelve 403 o «Key limit exceeded» | Abre los ajustes de esa API key y fija un límite total mayor que cero. Revisa además que el workspace tenga saldo/crédito aplicable. |
| SMTP: authentication failed | Usuario = correo completo; contraseña = contraseña del buzón; vuelve a comprobar Hostinger **Connect Apps & Devices**. |
| SMTP: timeout / no conecta | Confirma host y puerto. Prueba 465 SSL/TLS o 587 STARTTLS según lo que indica Hostinger y la red local. |
| Relay denied / remitente no permitido | El `From` debe corresponder al buzón autenticado. Revisa el correo de la fila `sender_accounts` y la credencial de n8n. |
| Mensaje queda en cola | Confirma workflow activo, ejecución de n8n, credencial `EMC SMTP` asignada a los dos nodos y `INTERNAL_API_KEY` compartida entre API y n8n. El tick recoge la cola si el webhook inmediato falla. |
| n8n no puede autenticar llamadas a API | Compara `INTERNAL_API_KEY` de API/n8n. Para el aviso de cola, compara `N8N_WEBHOOK_SECRET` de la API con la credencial `X-Webhook-Secret` de n8n. Recrea servicios después de editar variables. |
| No llega a la bandeja | Revisa spam, DNS del dominio (SPF/DKIM/DMARC), límites del proveedor y el estado de la ejecución n8n. No reintentes en lote hasta entender el primer fallo. |

No pegues en un reporte el `.env`, la contraseña SMTP, la clave IA, el contenido
de cookies ni cabeceras de autenticación. Redacta esos valores antes de compartir
salidas de comandos o capturas.

## Fuentes oficiales

- Hostinger: [crear buzones](https://www.hostinger.com/support/1583217-how-to-create-and-manage-mailboxes-for-hostinger-email/), [configuración del cliente SMTP](https://www.hostinger.com/support/1575756-how-to-get-email-account-configuration-details-for-hostinger-email/), [DNS de correo](https://www.hostinger.com/support/8671319-set-up-a-domain-for-hostinger-email-manually/).
- n8n: [credenciales SMTP Send Email](https://docs.n8n.io/integrations/builtin/credentials/send-email/) y [importar/exportar workflows](https://docs.n8n.io/workflows/export-import/).
- Google: [Gemini API quickstart](https://ai.google.dev/gemini-api/docs/quickstart) y [AI Studio](https://aistudio.google.com/).
- Groq: [Quickstart](https://console.groq.com/docs/quickstart) y [crear claves](https://console.groq.com/keys).
- OpenRouter: [crear claves API](https://openrouter.ai/docs/api/api-reference/api-keys/create-keys).
- Configuración del propio proyecto: [docs/08 — Entornos y despliegue](docs/08-entornos-y-despliegue.md), [n8n/README.md](n8n/README.md) y [docs/11 — Guía de implementación](docs/11-guia-de-implementacion.md).
