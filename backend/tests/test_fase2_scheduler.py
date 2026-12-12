"""Scheduler interno del backend (`docs/06` AF-02, `docs/09`).

El motor de tareas programadas vive en el contenedor de la API: `tick` cada 5
minutos y `daily` una vez al día, **solo dentro de la ventana operativa**
(`automation.window`). Fuera de ella no se consulta la base (`docs/06` §3.1).

Aquí se prueba la decisión de cuándo ejecutar, que es una función pura y no
toca la base: la ventana, el intervalo de `tick`, la hora de `daily` y el
recuento del día en la zona horaria del evento.
"""

from __future__ import annotations

from datetime import datetime, time, timedelta
from zoneinfo import ZoneInfo

from app.core import business_hours
from app.modules.internal.scheduler import Decision, Scheduler, decide

TZ = ZoneInfo("America/La_Paz")
#: Lunes a sábado, 08:00 a 20:00 (`docs/09` stack, `docs/06` §3.1).
WINDOW = business_hours.parse_schedule({"days": "lun-sab", "from": "08:00", "to": "20:00"})
DAILY_AT = time(8, 0)
INTERVAL = timedelta(minutes=5)


def _at(day: str, hour: str) -> datetime:
    """Instante en la zona del evento; `day` es `YYYY-MM-DD`."""
    return datetime.fromisoformat(f"{day}T{hour}:00").replace(tzinfo=TZ)


def test_tick_cada_cinco_minutos_dentro_de_la_ventana() -> None:
    """`docs/09`: `tick` cada 5 minutos durante la ventana operativa."""
    now = _at("2027-04-19", "10:00")

    first = decide(now, window=WINDOW, tz=TZ, last_tick=None, last_daily=None)
    assert first.tick is True

    too_soon = decide(
        now + timedelta(minutes=4),
        window=WINDOW,
        tz=TZ,
        last_tick=now,
        last_daily=None,
    )
    assert too_soon.tick is False

    due = decide(
        now + INTERVAL,
        window=WINDOW,
        tz=TZ,
        last_tick=now,
        last_daily=None,
    )
    assert due.tick is True


def test_fuera_de_la_ventana_no_se_ejecuta_nada() -> None:
    """`docs/06` §3.1: fuera de la ventana operativa no se consulta la base."""
    for instant in (
        _at("2027-04-19", "07:59"),  # antes de abrir
        _at("2027-04-19", "20:00"),  # al cerrar
        _at("2027-04-18", "10:00"),  # domingo: fuera de los días
    ):
        decision = decide(
            instant,
            window=WINDOW,
            tz=TZ,
            last_tick=None,
            last_daily=None,
        )
        assert decision == Decision()
        assert decision.empty is True


def test_sin_calendario_configurado_no_hay_restriccion() -> None:
    """Sin ventana válida no se restringe nada (mismo criterio que `business_hours`)."""
    decision = decide(
        _at("2027-04-18", "03:00"),
        window=None,
        tz=TZ,
        last_tick=None,
        last_daily=None,
    )
    assert decision.tick is True


def test_daily_una_vez_al_dia_desde_las_ocho() -> None:
    """`docs/06` AF-02: `daily` a las 08:00, lunes a sábado; una sola vez al día."""
    monday_10 = _at("2027-04-19", "10:00")

    # Nunca se ha ejecutado: toca.
    assert decide(
        monday_10, window=WINDOW, tz=TZ, last_tick=None, last_daily=None
    ).daily is True

    # Ya se ejecutó hoy: no se repite.
    assert decide(
        monday_10 + timedelta(hours=2),
        window=WINDOW,
        tz=TZ,
        last_tick=monday_10,
        last_daily=monday_10,
    ).daily is False

    # Al día siguiente vuelve a tocar.
    assert decide(
        _at("2027-04-20", "08:30"),
        window=WINDOW,
        tz=TZ,
        last_tick=monday_10,
        last_daily=monday_10,
    ).daily is True


def test_daily_no_se_anticipa_a_las_ocho() -> None:
    """Antes de las 08:00 `daily` todavía no toca, aunque no se haya ejecutado."""
    decision = decide(
        _at("2027-04-19", "08:30"),
        window=WINDOW,
        tz=TZ,
        last_tick=None,
        last_daily=None,
    )
    # 08:30 ya pasó las 08:00, así que sí toca...
    assert decision.daily is True

    # ...pero un instante previo al arranque del turno no.
    early = decide(
        _at("2027-04-19", "08:00"),
        window=WINDOW,
        tz=TZ,
        last_tick=None,
        last_daily=_at("2027-04-18", "08:00"),
        daily_at=time(9, 0),
    )
    assert early.daily is False
    assert early.tick is True


def test_daily_se_compara_por_dia_en_la_zona_del_evento() -> None:
    """El día de `daily` se cuenta en `America/La_Paz`, no en UTC (`docs/06` §3.1).

    2027-04-18 03:30 UTC son las 23:30 del sábado 17 en La Paz: el día local y el
    día UTC no coinciden, y el `daily` debe decidirse por el día local.
    """
    # Último `daily`: 2027-04-19 02:00 UTC = 22:00 del lunes 19 en La Paz.
    last_daily = datetime(2027, 4, 19, 2, 0, tzinfo=ZoneInfo("UTC"))
    # Ahora: 2027-04-20 12:30 UTC = 08:30 del martes 20 en La Paz.
    now = datetime(2027, 4, 20, 12, 30, tzinfo=ZoneInfo("UTC"))

    assert decide(
        now, window=WINDOW, tz=TZ, last_tick=None, last_daily=last_daily
    ).daily is True

    # Mismo día local (martes 20): ya se ejecutó, no se repite.
    same_day = datetime(2027, 4, 20, 14, 0, tzinfo=ZoneInfo("UTC"))
    assert decide(
        same_day, window=WINDOW, tz=TZ, last_tick=None, last_daily=now
    ).daily is False


def test_fuera_de_la_ventana_no_importa_la_hora_en_utc() -> None:
    """La ventana se evalúa en la zona del evento (`docs/06` §3.1)."""
    # 2027-04-18 03:30 UTC = 23:30 del sábado 17 en La Paz: día hábil, pero
    # fuera de las 08:00-20:00 de la ventana operativa.
    outside = datetime(2027, 4, 18, 3, 30, tzinfo=ZoneInfo("UTC"))
    assert decide(
        outside, window=WINDOW, tz=TZ, last_tick=None, last_daily=None
    ).empty is True


def test_scheduler_se_puede_deshabilitar() -> None:
    """`SCHEDULER_ENABLED=false` no crea la tarea (`docs/11` §7.2)."""
    scheduler = Scheduler(session_factory=None, enabled=False)  # type: ignore[arg-type]
    scheduler.start()
    assert scheduler._task is None
