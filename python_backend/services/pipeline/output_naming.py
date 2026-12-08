"""Sortable names for participant outputs without changing UTC payload metadata."""

from datetime import datetime, timedelta, timezone
from uuid import UUID

# Argentina currently observes UTC-03:00 year-round. A fixed offset also works
# on Windows without requiring an external IANA tzdata installation.
ARGENTINA_TIMEZONE = timezone(timedelta(hours=-3), name="America/Argentina/Buenos_Aires")


def output_stem(stage: str, run_id: UUID) -> str:
    """Capture one local timestamp; reuse the returned stem for related assets."""
    timestamp = datetime.now(ARGENTINA_TIMEZONE).strftime("%Y-%m-%d_%H-%M-%S")
    return f"{stage}_v1_{timestamp}_{str(run_id)[:8]}"
