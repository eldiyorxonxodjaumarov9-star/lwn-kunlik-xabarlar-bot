from __future__ import annotations

import logging
from typing import Callable

from apscheduler.schedulers.blocking import BlockingScheduler
from apscheduler.triggers.cron import CronTrigger

logger = logging.getLogger(__name__)


def build_morning_scheduler(
    job: Callable[[], None],
    *,
    timezone: str = "Asia/Tashkent",
    hour: int = 8,
    minute: int = 0,
) -> BlockingScheduler:
    scheduler = BlockingScheduler(timezone=timezone)
    scheduler.add_job(
        job,
        CronTrigger(hour=hour, minute=minute, timezone=timezone),
        id="lwn_daily_report",
        replace_existing=True,
        max_instances=1,
        coalesce=True,
    )
    logger.info("Jadval: har kuni %02d:%02d (%s)", hour, minute, timezone)
    return scheduler
