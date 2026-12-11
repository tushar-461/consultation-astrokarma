from decimal import Decimal

from django.conf import settings
from django.db import models


class Wallet(models.Model):
    """Prepaid wallet — one per user. Balance must never go negative."""

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="wallet",
    )
    balance = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        default=Decimal("0.00"),
    )

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=models.Q(balance__gte=0),
                name="wallet_balance_non_negative",
            ),
        ]

    def __str__(self) -> str:
        return f"Wallet({self.user_id}) balance={self.balance}"


class RechargeTransaction(models.Model):
    """Mock recharge lifecycle: pending → success | failed."""

    class Status(models.TextChoices):
        PENDING = "pending", "Pending"
        SUCCESS = "success", "Success"
        FAILED = "failed", "Failed"

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="recharge_transactions",
    )
    amount = models.DecimalField(max_digits=12, decimal_places=2)
    reference = models.CharField(max_length=64, unique=True)
    status = models.CharField(
        max_length=20,
        choices=Status.choices,
        default=Status.PENDING,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"Recharge({self.reference}) {self.status} {self.amount}"


class WalletLedger(models.Model):
    """
    Immutable audit trail of wallet balance changes.

    Idempotency: UniqueConstraint on (type, reference) prevents double-credit
    for the same recharge reference, and double-charge for the same
    session minute (reference = "{session_id}:{minute_number}").
    """

    class EntryType(models.TextChoices):
        RECHARGE = "RECHARGE", "Recharge"
        SESSION_CHARGE = "SESSION_CHARGE", "Session Charge"

    wallet = models.ForeignKey(
        Wallet,
        on_delete=models.CASCADE,
        related_name="ledger_entries",
    )
    amount = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        help_text="Signed amount: positive for credit, negative for debit.",
    )
    type = models.CharField(max_length=20, choices=EntryType.choices)
    reference = models.CharField(max_length=128)
    balance_after = models.DecimalField(max_digits=12, decimal_places=2)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["type", "reference"],
                name="wallet_ledger_unique_type_reference",
            ),
        ]

    def __str__(self) -> str:
        return f"Ledger({self.type}:{self.reference}) {self.amount}"
