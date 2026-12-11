"""
Wallet helpers: create wallet, recharge, credit/debit, ledger writes.

Views call these functions. Keep money rules here, not in views.
"""

from __future__ import annotations

import uuid
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from .exceptions import InsufficientBalance, InvalidRecharge
from .models import RechargeTransaction, Wallet, WalletLedger


def get_or_create_wallet(user) -> Wallet:
    wallet, _ = Wallet.objects.get_or_create(user=user)
    return wallet


@transaction.atomic
def initiate_recharge(user, amount: Decimal) -> RechargeTransaction:
    amount = Decimal(amount)
    if amount <= 0:
        raise InvalidRecharge("Recharge amount must be greater than zero.")

    get_or_create_wallet(user)
    reference = uuid.uuid4().hex
    return RechargeTransaction.objects.create(
        user=user,
        amount=amount,
        reference=reference,
        status=RechargeTransaction.Status.PENDING,
    )


@transaction.atomic
def complete_recharge_callback(
    reference: str,
    status: str,
) -> RechargeTransaction:
    """
    Apply a mock payment webhook.

    Safe to call more than once for the same successful reference:
    the wallet is credited only the first time.
    """
    try:
        txn = (
            RechargeTransaction.objects.select_for_update()
            .get(reference=reference)
        )
    except RechargeTransaction.DoesNotExist as exc:
        raise RechargeTransaction.DoesNotExist(
            f"No recharge found for reference '{reference}'."
        ) from exc

    status = status.lower().strip()
    if status not in (
        RechargeTransaction.Status.SUCCESS,
        RechargeTransaction.Status.FAILED,
    ):
        raise InvalidRecharge("Status must be 'success' or 'failed'.")

    # Already finished — only allow the same outcome again (idempotent).
    if txn.status == RechargeTransaction.Status.SUCCESS:
        if status == RechargeTransaction.Status.SUCCESS:
            return txn
        raise InvalidRecharge(
            "Recharge already succeeded; cannot mark it as failed."
        )

    if txn.status == RechargeTransaction.Status.FAILED:
        if status == RechargeTransaction.Status.FAILED:
            return txn
        raise InvalidRecharge(
            "Recharge already failed; cannot mark it as success."
        )

    # Pending → success or failed
    if status == RechargeTransaction.Status.FAILED:
        txn.status = RechargeTransaction.Status.FAILED
        txn.completed_at = timezone.now()
        txn.save(update_fields=["status", "completed_at"])
        return txn

    # Pending → success: credit once
    wallet = (
        Wallet.objects.select_for_update()
        .get(user=txn.user)
    )
    wallet.balance = wallet.balance + txn.amount
    wallet.save(update_fields=["balance"])

    WalletLedger.objects.create(
        wallet=wallet,
        amount=txn.amount,
        type=WalletLedger.EntryType.RECHARGE,
        reference=txn.reference,
        balance_after=wallet.balance,
    )

    txn.status = RechargeTransaction.Status.SUCCESS
    txn.completed_at = timezone.now()
    txn.save(update_fields=["status", "completed_at"])
    return txn


@transaction.atomic
def debit_wallet(
    wallet: Wallet,
    amount: Decimal,
    reference: str,
    type: str,
) -> WalletLedger:
    """
    Subtract amount from the wallet and write a ledger row.

    Safe to call from another @transaction.atomic block (nested savepoint).
    Raises InsufficientBalance if there is not enough money.
    """
    amount = Decimal(amount)
    if amount <= 0:
        raise InvalidRecharge("Debit amount must be greater than zero.")

    locked = Wallet.objects.select_for_update().get(pk=wallet.pk)
    if locked.balance < amount:
        raise InsufficientBalance(
            f"Need {amount}, but wallet only has {locked.balance}."
        )

    locked.balance = locked.balance - amount
    locked.save(update_fields=["balance"])

    return WalletLedger.objects.create(
        wallet=locked,
        amount=-amount,
        type=type,
        reference=reference,
        balance_after=locked.balance,
    )
