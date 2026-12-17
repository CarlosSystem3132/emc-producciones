# Workflows versionados, sin secretos

n8n **solo envía el correo** (`docs/06` §3). Son dos workflows:

- `dispatch_outbound` (Fase 2): toma los mensajes de `outbound_messages` y los
  envía por SMTP desde el correo de EMC.
- `error_notify` (menor): avisa por correo al administrador ante un error.

Las tareas `tick` y `daily` **no están en n8n**: las dispara Northflank Cron sobre
los endpoints internos `/v1/internal/automation/*` (AF-02). El respaldo es manual
desde el panel (`docs/03` §3.12).

Importación, credenciales requeridas y activación: ../README.md.
