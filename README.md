# Paquete de documentación — Plataforma Comercial EMC Expo El Alto 2027

Versión 1.5 · 16 de diciembre de 2026

Plataforma web para gestionar la comercialización de stands, paquetes, reservas, empresas expositoras, seguimiento comercial y reportes de la **Expo Inmobiliaria y Construcción EMC El Alto 2027**.

## Objetivo

Centralizar y automatizar el proceso comercial de EMC Producciones para alcanzar el 100% de ocupación de los 52 stands (36 interiores y 16 exteriores para maquinaria pesada).

## Estado actual

El frontend público ya fue reconstruido en Astro y se encuentra operativo.

## Contenido

El desarrollo sigue las fases de `docs/09` y conserva el alcance definido en
`docs/01`. Las decisiones aprobadas y reglas que prevalecen sobre versiones anteriores están registradas en `docs/12`; todos los documentos deben interpretarse de forma coherente con esa línea base. Este índice reúne las especificaciones y recursos del proyecto:

```
README.md                                   este índice
AGENTS.md                                   reglas de trabajo para la IA que desarrolla
docs/
  01-objetivos-y-alcances.md                problema, objetivos, alcance y datos de negocio
  02-arquitectura.md                        componentes, reparto API / n8n / Northflank Cron, bloqueo atómico y vencimientos
  03-especificacion-de-paneles.md           pantallas flotantes, campos y botones; anexo de plantillas
  04-modelo-de-datos.md                     modelo de datos, estados, permisos, API (incluida la interna de n8n), seguridad
  05-flujos-por-rol.md                      qué hace cada rol, paso a paso
  06-flujos-de-automatizacion.md            flujos AF-xx, workflows SMTP/IMAP, Cron externo, chat solo FAQ (sin IA), aceptación
  07-diseno-de-plantillas.md                diseño EXPOINCO, variables, bloques y render PDF
  08-entornos-y-despliegue.md               local, Render, Neon, Northflank (n8n), R2, Hostinger, variables
  09-plan-de-desarrollo.md                  stack definitivo y plan por fases
  10-skill_versiones-stack-emc-expo-2027.md versiones del stack
  11-guia-de-implementacion.md            guía práctica: local, Docker, migraciones, configuración
  12-decisiones-y-aceptacion.md            decisiones aprobadas v1.5 y escenarios de aceptación
  13-historial-de-cambios.md                resumen de cambios y alcance de la entrega v1.5
  14-estado-de-implementacion.md            inventario real del código y desviaciones frente a la documentación
  15-guia-de-arranque-desde-cero.md         pasos detallados desde cero: Docker, migraciones, semilla, n8n, correo, claves y despliegue por servicio
  16-funcionalidades-por-rol.md             qué puede hacer cada rol y para qué sirve cada función, en lenguaje sin tecnicismos (versión PDF: `16-funcionalidades-por-rol.pdf`, 18 páginas, lista para presentar)
templates/
  layouts/expoinco/                         layouts: membrete, invitación comercial, CSS, fuentes, logo, iconos
```

## Orden de lectura

`AGENTS.md` → `docs/01` → `docs/12` → `docs/10` → `docs/09` → el resto según la tarea.

## Reglas de desarrollo

- No reconstruir la página web existente.
- Analizar primero el código fuente Astro existente.
- Reutilizar la estructura y el diseño actuales.
- Agregar únicamente los módulos faltantes.
- Todo responsive; detalles y formularios en ventanas flotantes.
- Mantener el código modular, tipado y documentado.
