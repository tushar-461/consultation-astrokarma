from decimal import Decimal

from django.conf import settings
from django.db import models


class ConsultationSession(models.Model):
    """
    1:1 consultation session with an explicit state machine.

    rate_per_minute is copied from settings.SESSION_RATE_PER_MINUTE at
    creation and must remain frozen once the session is in_progress.
    """

    class Status(models.TextChoices):
        UNASSIGNED = "unassigned", "Unassigned"
        ASSIGNED = "assigned", "Assigned"
        ACCEPTED_BY_PROVIDER = "accepted_by_provider", "Accepted by Provider"
        IN_PROGRESS = "in_progress", "In Progress"
        COMPLETED = "completed", "Completed"
        CANCELLED = "cancelled", "Cancelled"

    class EndedBy(models.TextChoices):
        USER = "user", "User"
        PROVIDER = "provider", "Provider"
        SYSTEM = "system", "System"

    class EndReason(models.TextChoices):
        USER_ENDED = "user_ended", "User Ended"
        PROVIDER_ENDED = "provider_ended", "Provider Ended"
        INSUFFICIENT_BALANCE = "insufficient_balance", "Insufficient Balance"
        CANCELLED = "cancelled", "Cancelled"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="consultation_sessions",
    )
    provider = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="provider_sessions",
    )
    status = models.CharField(
        max_length=32,
        choices=Status.choices,
        default=Status.UNASSIGNED,
    )
    rate_per_minute = models.DecimalField(
        max_digits=10,
        decimal_places=2,
        default=Decimal("0.00"),
        help_text="Copied from SESSION_RATE_PER_MINUTE; frozen at session start.",
    )
    started_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    billed_minutes = models.PositiveIntegerField(default=0)
    total_billed = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
    )
    ended_by = models.CharField(
        max_length=20,
        choices=EndedBy.choices,
        null=True,
        blank=True,
    )
    end_reason = models.CharField(
        max_length=64,
        choices=EndReason.choices,
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            # A user may have at most one in_progress session at a time.
            models.UniqueConstraint(
                fields=["user"],
                condition=models.Q(status="in_progress"),
                name="one_in_progress_session_per_user",
            ),
        ]

    def __str__(self) -> str:
        return f"Session({self.pk}) user={self.user_id} status={self.status}"
