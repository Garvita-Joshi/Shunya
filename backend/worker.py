"""Independent solver worker process consuming AWS SQS optimisation jobs with graceful shutdown."""

from __future__ import annotations

import logging
import signal
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))
if str(ROOT_DIR / "src") not in sys.path:
    sys.path.insert(0, str(ROOT_DIR / "src"))

from backend.core.config import get_settings  # noqa: E402
from backend.core.logging import configure_structured_logging  # noqa: E402
from backend.services.job_queue import SQSJobQueueBackend  # noqa: E402

logger = logging.getLogger("shunya.worker")


def run_worker() -> None:
    cfg = get_settings()
    configure_structured_logging(json_logs=cfg.log_json)
    if not cfg.sqs_queue_url:
        raise RuntimeError("Cannot start SQS worker: SQS_QUEUE_URL is not set.")

    backend = SQSJobQueueBackend()
    shutting_down = False

    def _handle_signal(signum: int, _frame: object) -> None:
        nonlocal shutting_down
        logger.info("Received signal %s; draining current job and shutting down gracefully...", signum)
        shutting_down = True

    signal.signal(signal.SIGTERM, _handle_signal)
    signal.signal(signal.SIGINT, _handle_signal)

    logger.info("Shunya independent solver worker started (queue=%s)", cfg.sqs_queue_url)
    while not shutting_down:
        try:
            backend.poll_once(max_messages=1)
        except Exception as exc:
            logger.exception("Worker poll iteration failed: %s", exc)
    logger.info("Shunya solver worker exited cleanly.")


if __name__ == "__main__":
    run_worker()
