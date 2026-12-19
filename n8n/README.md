# n8n — envío de correo de la Plataforma Comercial EMC

`docs/02` §1.1 y §1.2 · `docs/06` §3 · `docs/08` §4

n8n **solo envía el correo**. Toda la regla de negocio vive en la API; n8n toma
los mensajes ya preparados y los envía por SMTP desde el buzón de EMC. **n8n no
accede a la base de datos**: solo llama a `/v1/internal/*`.

## Los 3 workflows

| Workflow | Disparador | Llamada a la API | Fase |
|---|---|---|---|
| `dispatch_outbound` | Cada minuto en la ventana operativa + webhook `outbound-ready` | `POST /v1/internal/outbound/claim` → envía → `POST /v1/internal/outbound/{id}/result` | 2 |
| `ingest_inbound` | IMAP Trigger del buzón EMC | Normaliza el mensaje → `POST /v1/internal/inbound/ingest` (AF-03B) | 3 |
| `error_notify` | Error Trigger | `POST /v1/internal/alerts/system` | 2 |

> **`tick` y `daily` no están en n8n.** Los dispara Northflank Cron llamando a
> `/v1/internal/automation/tick` y `/automation/daily` (`docs/06` AF-02,
> `docs/08` §11.1): la liberación de bloqueos, las alertas y el seguimiento
> funcionan aunque n8n esté caído.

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
  ingest_inbound.json
  error_notify.json
```
