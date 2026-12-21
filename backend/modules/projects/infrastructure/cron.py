"""Adaptador `ScheduleValidator`: valida el cron con APScheduler."""

from __future__ import annotations

from apscheduler.triggers.cron import CronTrigger


class ApschedulerCronValidator:
    def check(self, expr: str) -> None:
        CronTrigger.from_crontab(expr)
