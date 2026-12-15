"""Timer-triggered Azure Function blueprint for 24h and 1h appointment reminders (Phase 9)."""

import azure.functions as func
import structlog

logger = structlog.get_logger(__name__)
bp = func.Blueprint()


@bp.timer_trigger(
    schedule="%REMINDER_TIMER_SCHEDULE%",
    arg_name="timer",
    run_on_startup=False,
)
def scan_due_reminders(timer: func.TimerRequest) -> None:
    """Scan due 24-hour and 1-hour Notification rows and enqueue idempotent dispatch jobs.

    Full SQL + Azure Queue Storage wiring is implemented in Phase 9 after database models
    (Phase 2) and appointment booking (Phase 7) are complete.
    """
    logger.info("reminder_worker_triggered", past_due=timer.past_due)
