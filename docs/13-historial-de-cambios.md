# Historial de cambios — documentación EMC v1.5

**Fecha:** 16 de diciembre de 2026  
**Base:** paquete documental v1.4 entregado por el propietario  
**Estado:** documentación funcional y técnica consolidada; pendiente de implementación y pruebas de aceptación en código.

## 1. Cambios principales

- Eliminada la contradicción que excluía la liberación automática de reservas. Se especifican el bloqueo inicial, aviso previo, inicio de negociación, vencimiento y liberación automática.
- Incorporado el plazo de negociación configurable por el administrador, aviso 10 minutos antes y extensión solo administrativa con motivo y auditoría.
- Diferenciadas las reservas `bloqueo_temporal`, `en_negociacion`, `reservado`, `vendido`, `expirada` y `cancelada`. Una reserva formalmente confirmada por el cliente deja de vencer por el temporizador de negociación.
- Cambiada la asignación automática: menor cantidad de empresas activas en cartera, no menor cantidad de leads; desempate rotativo y persistencia del propietario existente.
- Incorporada la aprobación administrativa de importaciones CSV presentadas por ejecutivos, con aprobación/rechazo individual o masivo.
- Definidos los tres modos de importación administrativa: reparto equitativo, ejecutivo específico o sin asignar.
- Cambiada la invitación inicial: se encola tras importación administrativa confirmada o aprobación de filas ejecutivas; texto plano, sin adjuntos; eliminada la espera global de 24 horas y el modo automático/manual anterior.
- Centralizados `From` y `Reply-To` en `ventas@expoinmobiliariayconstruccion.com`. Añadido el flujo IMAP entrante, correlación por cabeceras y bandeja administrativa para mensajes ambiguos.
- Reemplazado el scheduler residente en FastAPI/Render por dos Cron Jobs de Northflank: `tick` cada minuto y `daily` a las 08:00.
- Actualizada la constancia con empresa, stand, paquete, precio aplicado, moneda, ejecutivo y vencimiento. El correo de confirmación usa enlace firmado temporal y no adjunta el PDF.
- Alineados paneles, API, modelo de datos, flujos por rol, automatizaciones, despliegue, plan por fases, guía de implementación y reglas de agentes.

## 2. Archivos actualizados

`README.md`, `AGENTS.md`, `docs/01` a `docs/11`; se incorpora `docs/12-decisiones-y-aceptacion.md` y este historial.

## 3. Recursos preservados

Se preservan sin modificación los layouts, fuentes, logo, CSS y plantillas Jinja2 que venían en `templates/layouts/expoinco/`. No se rediseñó el sitio público ni se alteraron datos originales del catálogo.

El ZIP recibido no contenía el directorio `design/` aunque algunos documentos anteriores lo citaban. `docs/07` deja constancia de esa ausencia y no afirma que las pruebas visuales históricas hayan sido repetidas en esta entrega.

## 4. Alcance de esta entrega

Esta entrega modifica únicamente documentación. No genera migraciones Alembic, endpoints, workflows JSON, credenciales, cron jobs desplegados ni cambios en el repositorio de código. Esos artefactos deberán implementarse siguiendo esta línea base y validarse con los escenarios `EMC-001` a `EMC-019` de `docs/12`.
