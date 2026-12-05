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
| `daily` | Diario 08:00 | `POST /v1/internal/daily` | 3 |
| `error_notify` | Error Trigger | `POST /v1/internal/alerts/system` | 5 |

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

Los JSON se entregan al implementar su fase (`docs/09` §1); hasta entonces este
directorio queda vacío a propósito.

## Importación en n8n

1. n8n Community (versión fijada en `docs/10`) desplegado en Northflank.
2. **Workflows → Import from File** y cargar cada JSON de `workflows/`.
3. Crear la credencial SMTP por cuenta de envío, con **el mismo nombre** que
   `sender_accounts.n8n_credential` de la base (`docs/04` §1.1). n8n la referencia
   por nombre; la API nunca guarda la contraseña SMTP.
4. Verificar `API_BASE_URL`, `INTERNAL_API_KEY` y `N8N_WEBHOOK_SECRET` (§5 de
   `docs/08`).
5. Activar los workflows y comprobar en `GET /health/automation` que la API ve el
   latido.

## Zona horaria y purga

`America/La_Paz`. Ejecuciones purgadas a los 7 días (`EXECUTIONS_DATA_MAX_AGE`).
