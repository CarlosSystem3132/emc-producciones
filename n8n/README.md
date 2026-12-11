# n8n — orquestación de la Plataforma Comercial EMC

`docs/02` §1.1 y §1.2 · `docs/06` §3 · `docs/08` §4

n8n **orquesta, no decide**. Toda la regla de negocio vive en la API; n8n solo
programa ejecuciones y envía el correo por SMTP desde el buzón de EMC. **n8n no
accede a la base de datos**: solo llama a `/v1/internal/*`.

## Los 4 workflows

| Workflow | Disparador | Llamada a la API | Fase |
|---|---|---|---|
| `dispatch_outbound` | Cada minuto en la ventana operativa + webhook `outbound-ready` | `POST /v1/internal/outbound/claim` → envía → `POST /v1/internal/outbound/{id}/result` | 2 |
| `tick` | Cada 5 min en la ventana operativa | `POST /v1/internal/tick` | 2 |
| `daily` | Diario 08:00 (lun–sáb) | `POST /v1/internal/daily` | 5 |
| `error_notify` | Error Trigger | `POST /v1/internal/alerts/system` | 2 |

El contrato completo de cada endpoint está en `docs/04` §6.5 y los flujos en
`docs/06` §3. Autenticación:

- **n8n → API:** cabecera `X-Internal-Key` (comparación en tiempo constante).
- **API → n8n:** cabecera `X-Webhook-Secret` en `outbound-ready`.

Si un webhook se pierde, la siguiente ejecución programada recoge el trabajo
desde la base: ningún envío depende de que el webhook llegue.

## Contenido de `workflows/`

Aquí se guardan los **JSON exportados de n8n, sin credenciales**. Las
credenciales SMTP viven solo en n8n (`docs/08` §4) y nunca se suben al
repositorio.

```
workflows/
  dispatch_outbound.json
  tick.json
  daily.json
  error_notify.json
```

Los tres primeros corresponden a Fase 2 y `daily` a Fase 5. Sin la alerta de
respaldo antiguo: el dueño decidió que el respaldo es manual desde el panel
(`docs/09` §17).

## Importación en n8n

1. n8n Community (versión fijada en `docs/10`) desplegado en Northflank.
2. **Workflows → Import from File** y cargar cada JSON de `workflows/`.
3. Crear `EMC Internal API` como credencial **Header Auth** con cabecera
   `X-Internal-Key` y el secreto de `INTERNAL_API_KEY`.
4. Crear `EMC Webhook Secret` como credencial **Header Auth** con cabecera
   `X-Webhook-Secret` y el secreto compartido con la API.
5. Crear la credencial SMTP `EMC SMTP` en n8n. La fila activa de
   `sender_accounts` debe referenciar ese nombre en `n8n_credential`; el remitente
   configurado allí debe corresponder al correo EMC. Las claves SMTP no salen de
   n8n.
6. Definir `API_BASE_URL` en el entorno n8n y permitir acceso a esa variable en
   expresiones (`N8N_BLOCK_ENV_ACCESS_IN_NODE=false`). Dar edición de workflows
   solo a administradores de confianza, porque n8n puede leer variables de su
   propio entorno. El valor debe ser la URL base HTTPS sin `/` final.
7. Importar y probar primero con Mailpit; después activar en producción y
   comprobar `GET /health/automation` y la recepción real de un correo.

`dispatch_outbound` reintenta errores HTTP transitorios. El SMTP debe informar el
resultado a la API: esta aplica el retroceso de 5, 15 y 45 minutos y el máximo de
intentos de `docs/06` AF-03.

## Zona horaria y purga

`America/La_Paz`. Ejecuciones purgadas a los 7 días (`EXECUTIONS_DATA_MAX_AGE`).
