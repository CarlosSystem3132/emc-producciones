"""Horas laborales (`docs/03` §3.12 «Horario», `docs/06` AF-02).

`business.hours` comparte forma con `automation.window` (`docs/04` §1.1):
`{"days": "lun-vie", "from": "08:00", "to": "18:00"}`. `business.timezone` fija la
zona horaria de la organización. Los umbrales «4 horas laborales» (alerta de
primer contacto) y «7 días de inactividad» se miden sobre este calendario y no
sobre horas de reloj.

Sin calendario configurado (`{}`) no hay restricción: cuenta el tiempo de reloj.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# 1 = lunes … 7 = domingo (ISO), igual que `datetime.isoweekday()`.
DAY_NAMES: dict[str, int] = {
    "lun": 1,
    "mar": 2,
    "mie": 3,
    "jue": 4,
    "vie": 5,
    "sab": 6,
    "dom": 7,
}

DEFAULT_TIMEZONE = "America/La_Paz"


@dataclass(frozen=True)
class Schedule:
    """Calendario laboral. `days` vacío = todos los días."""

    days: frozenset[int]
    start: time
    end: time

    @property
    def restricted(self) -> bool:
        return bool(self.days) and self.end > self.start


def parse_schedule(value: object) -> Schedule | None:
    """Interpreta `business.hours`; devuelve `None` si no hay calendario válido.

    Admite días como rango (`"lun-sab"`), lista (`"lun,vie"`) o día único
    (`"lun"`). Con horario vacío o invertido no se restringe nada.
    """
    if not isinstance(value, dict):
        return None
    raw_days = value.get("days")
    raw_from = value.get("from")
    raw_to = value.get("to")
    if not raw_from or not raw_to:
        return None
    try:
        start = time.fromisoformat(str(raw_from))
        end = time.fromisoformat(str(raw_to))
    except ValueError:
        return None
    days = _parse_days(raw_days)
    return Schedule(days=frozenset(days), start=start, end=end)


def _parse_days(raw: object) -> set[int]:
    if not raw:
        return set()
    tokens = [token.strip().lower() for token in str(raw).replace("\u2013", "-").split(",")]
    days: set[int] = set()
    for token in tokens:
        if not token:
            continue
        if "-" in token:
            first, _, last = token.partition("-")
            start = DAY_NAMES.get(first[:3])
            end = DAY_NAMES.get(last[:3])
            if start is None or end is None:
                continue
            current = start
            while True:
                days.add(current)
                if current == end:
                    break
                current = current % 7 + 1
        else:
            weekday = DAY_NAMES.get(token[:3])
            if weekday is not None:
                days.add(weekday)
    return days


def timezone_or_utc(name: object) -> ZoneInfo:
    try:
        return ZoneInfo(str(name or DEFAULT_TIMEZONE))
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo("UTC")


def _day_window(day: date, schedule: Schedule, tz: ZoneInfo) -> tuple[datetime, datetime]:
    start = datetime.combine(day, schedule.start, tzinfo=tz)
    return start, datetime.combine(day, schedule.end, tzinfo=tz)


def business_hours_between(
    start: datetime,
    end: datetime,
    *,
    schedule: Schedule | None,
    tz: ZoneInfo,
) -> float:
    """Horas laborales transcurridas entre dos instantes."""
    if end <= start:
        return 0.0
    if schedule is None or not schedule.restricted:
        return (end - start).total_seconds() / 3600

    local_start = start.astimezone(tz)
    local_end = end.astimezone(tz)
    total = 0.0
    day = local_start.date()
    while day <= local_end.date():
        if not schedule.days or day.isoweekday() in schedule.days:
            window_start, window_end = _day_window(day, schedule, tz)
            overlap_start = max(local_start, window_start)
            overlap_end = min(local_end, window_end)
            if overlap_end > overlap_start:
                total += (overlap_end - overlap_start).total_seconds() / 3600
        day += timedelta(days=1)
    return total


def add_business_hours(
    start: datetime, hours: float, *, schedule: Schedule | None, tz: ZoneInfo
) -> datetime:
    """Instante en el que se cumplen `hours` horas laborales desde `start`."""
    if hours <= 0:
        return start
    if schedule is None or not schedule.restricted:
        return start + timedelta(hours=hours)

    remaining = hours * 3600
    local = start.astimezone(tz)
    day = local.date()
    cursor = local
    while remaining > 0:
        if not schedule.days or day.isoweekday() in schedule.days:
            window_start, window_end = _day_window(day, schedule, tz)
            if cursor < window_start:
                cursor = window_start
            if cursor < window_end:
                available = (window_end - cursor).total_seconds()
                if available >= remaining:
                    return cursor + timedelta(seconds=remaining)
                remaining -= available
        day += timedelta(days=1)
        cursor = datetime.combine(day, schedule.start, tzinfo=tz)
        if day > local.date() + timedelta(days=366):
            break  # calendario sin días laborales: no se alcanza nunca
    return cursor
