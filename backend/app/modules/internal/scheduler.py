"""Scheduler interno del backend: dispara `tick` y `daily` (`docs/06` AF-02, `docs/09`).

**Es el único motor de tareas programadas de la plataforma.** n8n no las
ejecuta: solo envía el correo (`docs/06` §3). El scheduler corre dentro del
contenedor de FastAPI y ejecuta las rutinas de `app.modules.internal.tasks`,
de modo que el seguimiento y los estados funcionan aunque n8n esté caído.

Reglas (`docs/06` §3.1):

1. **Ventana operativa** (`automation.window`, por omisión lunes a sábado de
   08:00 a 20:00 en `America/La_Paz`). **Fuera de ella no se consulta la base**: el
   plan gratuito de Neon la suspende tras 5 minutos de inactividad y tiene límite
   de cómputo mensual. El calendario se mantiene en memoria y se recarga solo
   cuando ya estamos dentro de la ventana.
2. **`tick`** cada 5 minutos durante la ventana.
3. **`daily`** una vez al día, desde las 08:00 (lunes a sábado). Si el proceso
   arrancó más tarde, se ejecuta al entrar en la ventana; se deduplica contra
   `automation_runs` para que un reinicio no lo repita.
4. **Idempotente:** las rutinas se pueden ejecutar dos veces sin duplicar
   efectos (`docs/06` §0.3); el scheduler solo decide cuándo.

`SCHEDULER_ENABLED=false` lo desactiva (pruebas y entornos donde no debe
correr). Sin workers ni colas externas: es una tarea `asyncio` del proceso.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from datetime import datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import business_hours
from app.core.clock import utc_now
from app.modules.internal import service as internal_service
from app.modules.internal import tasks
from app.modules.settings.service import get_setting

logger = logging.getLogger(__name__)

#: Separación entre ejecuciones de `tick` (`docs/09` stack).
TICK_INTERVAL = timedelta(minutes=5)

#: Hora local de `daily` (`docs/06` AF-02: 08:00, lunes a sábado).
DAILY_AT = time(8, 0)

#: Granularidad de la espera: no se consulta la base para decidir el momento.
WAKE_INTERVAL = timedelta(seconds=30)

#: Si `automation.window` no se puede leer, se usa esta ventana.
DEFAULT_WINDOW: dict[str, str] = {"days": "lun-sab", "from": "08:00", "to": "20:00"}


@dataclass(frozen=True)
class Decision:
    """Tareas que corresponden ejecutar en un instante dado (sin tocar la base)."""

    tick: bool = False
    daily: bool = False

    @property
    def empty(self) -> bool:
        return not (self.tick or self.daily)


def decide(
    now: datetime,
    *,
    window: business_hours.Schedule | None,
    tz: ZoneInfo,
    last_tick: datetime | None,
    last_daily: datetime | None,
    interval: timedelta = TICK_INTERVAL,
    daily_at: time = DAILY_AT,
) -> Decision:
    """Qué tarea toca ejecutar. Función pura: se prueba sin base ni reloj real."""
    local = now.astimezone(tz)
    if not _inside_window(local, window):
        return Decision()

    tick_due = last_tick is None or (now - last_tick) >= interval
    daily_due = last_daily is None or local.date() > last_daily.astimezone(tz).date()
    if daily_due and local.time() < daily_at:
        daily_due = False
    return Decision(tick=tick_due, daily=daily_due)


def _inside_window(local: datetime, window: business_hours.Schedule | None) -> bool:
    """`True` si `local` cae dentro de la ventana operativa.

    Sin calendario configurado no hay restricción (`business_hours`), igual que
    en el resto del proyecto.
    """
    if window is None or not window.restricted:
        return True
    if window.days and local.isoweekday() not in window.days:
        return False
    return window.start <= local.time() < window.end


class Scheduler:
    """Bucle `asyncio` que dispara `tick` y `daily` dentro de la ventana."""

    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        enabled: bool = True,
        interval: timedelta = TICK_INTERVAL,
        daily_at: time = DAILY_AT,
        window_setting: str = "automation.window",
        timezone_setting: str = "business.timezone",
        run_tick: Callable[[AsyncSession], Awaitable[dict[str, Any]]] = tasks.run_tick,
        run_daily: Callable[[AsyncSession], Awaitable[dict[str, Any]]] = tasks.run_daily,
    ) -> None:
        self._session_factory = session_factory
        self._enabled = enabled
        self._interval = interval
        self._daily_at = daily_at
        self._window_setting = window_setting
        self._timezone_setting = timezone_setting
        self._run_tick = run_tick
        self._run_daily = run_daily
        self._task: asyncio.Task[None] | None = None
        self._window: business_hours.Schedule | None = None
        self._tz = business_hours.timezone_or_utc(None)
        self._window_loaded = False

    # ------------------------------------------------------------ ciclo de vida

    def start(self) -> None:
        if not self._enabled:
            logger.info("scheduler deshabilitado (SCHEDULER_ENABLED=false)")
            return
        if self._task is not None and not self._task.done():
            return
        self._task = asyncio.create_task(self._loop(), name="emc-scheduler")
        logger.info("scheduler iniciado")

    async def stop(self) -> None:
        task, self._task = self._task, None
        if task is None:
            return
        task.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await task
        logger.info("scheduler detenido")

    # ------------------------------------------------------------ bucle

    async def _loop(self) -> None:
        last_tick: datetime | None = None
        last_daily: datetime | None = None
        while True:
            try:
                await asyncio.sleep(WAKE_INTERVAL.total_seconds())
                await self._reload_window_if_open()
                decision = decide(
                    utc_now(),
                    window=self._window,
                    tz=self._tz,
                    last_tick=last_tick,
                    last_daily=last_daily,
                    interval=self._interval,
                    daily_at=self._daily_at,
                )
                if decision.empty:
                    continue
                # Antes de ejecutar se consulta la base, pero solo dentro de la
                # ventana: es precisamente donde la regla lo permite.
                last_daily = await self._due_daily_marker(last_daily)
                decision = decide(
                    utc_now(),
                    window=self._window,
                    tz=self._tz,
                    last_tick=last_tick,
                    last_daily=last_daily,
                    interval=self._interval,
                    daily_at=self._daily_at,
                )
                if decision.empty:
                    continue
                if decision.daily:
                    await self._execute(self._run_daily, "daily")
                    last_daily = utc_now()
                if decision.tick:
                    await self._execute(self._run_tick, "tick")
                    last_tick = utc_now()
            except asyncio.CancelledError:
                raise
            except Exception:  # el scheduler no debe morir
                logger.exception("ejecución del scheduler falló")

    async def _execute(
        self, runner: Callable[[AsyncSession], Awaitable[dict[str, Any]]], label: str
    ) -> None:
        async with self._session_factory() as session:
            try:
                result = await runner(session)
                await session.commit()
            except Exception:
                await session.rollback()
                logger.error("la tarea %s falló y se revirtió", label)
                raise
        logger.info("scheduler %s: %s", label, result)

    # ------------------------------------------------------------ ventana

    async def _reload_window_if_open(self) -> None:
        """Recarga el calendario solo si ya estamos dentro de la ventana.

        La primera lectura (y solo ella) ocurre al arrancar o al entrar en la
        ventana; fuera de la ventana no se consulta la base (`docs/06` §3.1).
        """
        if self._window_loaded and not _inside_window(utc_now().astimezone(self._tz), self._window):
            return
        async with self._session_factory() as session:
            window = business_hours.parse_schedule(await get_setting(session, self._window_setting))
            tz = business_hours.timezone_or_utc(await get_setting(session, self._timezone_setting))
        if not self._window_loaded:
            # Sin ventana documentada se usa la del stack (`docs/09`).
            self._window = window or business_hours.parse_schedule(DEFAULT_WINDOW)
            self._tz = tz
            self._window_loaded = True
            logger.info(
                "ventana operativa: %s",
                business_hours.parse_schedule(DEFAULT_WINDOW) if window is None else window,
            )
        elif window is not None:
            self._window, self._tz = window, tz

    async def _due_daily_marker(self, last_daily: datetime | None) -> datetime | None:
        """Deduplica `daily` frente a ejecuciones previas registradas.

        Un reinicio del proceso no debe repetir el `daily` del día: si ya hay una
        ejecución registrada hoy, se toma su fecha como última.
        """
        if last_daily is not None:
            return last_daily
        async with self._session_factory() as session:
            recorded = await internal_service.last_run_at(session, "daily")
        return recorded
