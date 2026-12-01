"""Display UTC events using a fresh reading of the PC's current timezone."""
from datetime import datetime, timedelta, timezone
from math import ceil

from PySide6.QtCore import QDateTime, QTimeZone

from aion_checklist.domain.schedules import as_utc


def system_local_datetime(instant):
    instant = as_utc(instant)
    # A fresh LocalTime QDateTime uses system APIs. Do not cache the system zone
    # or a local QDateTime across a Windows timezone change.
    local = QDateTime.fromMSecsSinceEpoch(int(instant.timestamp() * 1000), QTimeZone(QTimeZone.Initialization.LocalTime))
    date, time = local.date(), local.time()
    zone = timezone(timedelta(seconds=local.offsetFromUtc()), local.timeZoneAbbreviation())
    return datetime(date.year(), date.month(), date.day(), time.hour(), time.minute(), time.second(), time.msec() * 1000, zone)


class TimeDisplay:
    def __init__(self, tr, converter=None):
        self.tr = tr
        self.converter = converter or system_local_datetime

    def event(self, instant, *, short=False):
        local = self.converter(as_utc(instant))
        weekday = self.tr(f"weekday_{local.weekday()}")
        if short:
            pattern = "%d/%m %H:%M" if self.tr.language == "pt_BR" else "%m/%d %H:%M"
        else:
            pattern = "%d/%m/%Y %H:%M" if self.tr.language == "pt_BR" else "%Y-%m-%d %H:%M"
        return f"{weekday} {local.strftime(pattern)}"

    def zone_label(self, now):
        offset = int(self.converter(as_utc(now)).utcoffset().total_seconds())
        sign = "+" if offset >= 0 else "−"
        hours, remainder = divmod(abs(offset), 3600)
        return self.tr("local_zone", offset=f"GMT{sign}{hours:02}:{remainder // 60:02}")

    @staticmethod
    def countdown(event, now):
        seconds = max(0, ceil((as_utc(event) - as_utc(now)).total_seconds()))
        hours, remainder = divmod(seconds, 3600)
        return f"{hours:02}:{remainder // 60:02}:{remainder % 60:02}"
