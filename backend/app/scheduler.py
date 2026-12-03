import os
from apscheduler.schedulers.background import BackgroundScheduler
from .sync import sync_all

scheduler = BackgroundScheduler(timezone="Europe/Paris")

def start_scheduler():
    if scheduler.running:
        return
    hours = int(os.getenv("SYNC_INTERVAL_HOURS", "168"))
    scheduler.add_job(sync_all, "interval", hours=max(24, hours), id="weekly_sync", replace_existing=True, max_instances=1, coalesce=True)
    scheduler.start()
