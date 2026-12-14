import time
import logging
from datetime import timedelta

from celery import shared_task
from django.db import InterfaceError, OperationalError, transaction
from django.utils import timezone

from .models import Order


logger = logging.getLogger(__name__)


@shared_task(
    bind=True,
    name="library.expire_stale_pending_orders",
    autoretry_for=(OperationalError, InterfaceError),
    retry_backoff=True,
    retry_backoff_max=300,
    retry_jitter=True,
    max_retries=5,
)
def expire_stale_pending_orders(self):
    """
    Expire pending orders older than the configured timeout.

    Uses row-level locks to avoid racing with payment processing.
    """
    from django.conf import settings

    timeout_minutes = getattr(
        settings,
        "ORDER_PENDING_TIMEOUT_MINUTES",
        30,
    )

    cutoff = timezone.now() - timedelta(minutes=timeout_minutes)

    expired_count = 0

    with transaction.atomic():
        stale_orders = (
            Order.objects
            .select_for_update(skip_locked=True)
            .filter(
                status=Order.Status.PENDING,
                created_at__lte=cutoff,
            )
        )

        for order in stale_orders.iterator(chunk_size=100):
            order.status = Order.Status.EXPIRED
            order.save(update_fields=["status"])
            expired_count += 1

    logger.info(
        "Expired %s stale pending orders",
        expired_count,
    )

    return expired_count

# Week 11
@shared_task
def send_email_task():
    print("Sending email...")
    time.sleep(5)
    print("Email sent!")
    return "Email completed"


@shared_task
def generate_report():
    print("Generating report...")
    time.sleep(10)
    print("Report generated!")
    return "Report completed"


@shared_task
def export_tasks_to_csv():
    print("Exporting tasks...")
    time.sleep(5)
    print("Export completed!")
    return "CSV export completed"


@shared_task
def process_image():
    print("Processing image...")
    time.sleep(8)
    print("Image processing completed!")
    return "Image processed"


@shared_task
def send_task_notification(task_id):
    print(f"Notification for task {task_id}")


# Week 12
@shared_task
def successful_task():
    print("Task started")
    return "Task completed"


@shared_task
def failing_task():
    print("Task started")
    raise Exception("Something went wrong")



@shared_task(bind=True, max_retries=3, name="library.tasks.retrying_task")
def retrying_task(self):
    attempt = self.request.retries

    logger.info("Retry test: attempt %s", attempt + 1)

    # Simulate two temporary failures.
    if attempt < 2:
        try:
            raise RuntimeError("Simulated temporary failure")
        except RuntimeError as exc:
            logger.warning("Temporary failure: %s", exc)

            raise self.retry(
                exc=exc,
                countdown=5 * (2 ** attempt),
            )

    logger.info("Retry test succeeded after %s retries", attempt)

    return "Task completed successfully after retries"
