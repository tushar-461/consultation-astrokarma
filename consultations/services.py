"""
Consultation session state machine + per-minute billing.

Views call these helpers. Status changes go through TRANSITIONS only.
"""

from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from accounts.models import User
from wallet import services as wallet_services
from wallet.exceptions import InsufficientBalance
from wallet.models import Wallet, WalletLedger

from .exceptions import (
    InsufficientBalanceToStart,
    InvalidStateTransition,
    SessionPermissionDenied,
)
from .models import ConsultationSession

# Single source of truth: from_status -> set of allowed next statuses
TRANSITIONS: dict[str, set[str]] = {
    ConsultationSession.Status.UNASSIGNED: {
        ConsultationSession.Status.ASSIGNED,
        ConsultationSession.Status.CANCELLED,
    },
    ConsultationSession.Status.ASSIGNED: {
        ConsultationSession.Status.ACCEPTED_BY_PROVIDER,
        ConsultationSession.Status.CANCELLED,
    },
    ConsultationSession.Status.ACCEPTED_BY_PROVIDER: {
        ConsultationSession.Status.IN_PROGRESS,
        ConsultationSession.Status.CANCELLED,
    },
    ConsultationSession.Status.IN_PROGRESS: {
        ConsultationSession.Status.COMPLETED,
    },
    ConsultationSession.Status.COMPLETED: set(),
    ConsultationSession.Status.CANCELLED: set(),
}


def _now(now: datetime | None) -> datetime:
    return now if now is not None else timezone.now()


def _require_transition(
    session: ConsultationSession,
    new_status: str,
    action: str,
    expected_current: str | None = None,
) -> None:
    """Raise InvalidStateTransition if this move is not allowed."""
    current = session.status
    if expected_current is not None and current != expected_current:
        raise InvalidStateTransition(
            f"Cannot {action} session: current status is '{current}', "
            f"expected '{expected_current}'."
        )
    allowed = TRANSITIONS.get(current, set())
    if new_status not in allowed:
        raise InvalidStateTransition(
            f"Cannot {action} session: current status is '{current}', "
            f"expected a status that can move to '{new_status}'."
        )


def _completed_minutes(session: ConsultationSession, now: datetime) -> int:
    """Whole completed minutes since start (partial minute does not count yet)."""
    if not session.started_at:
        return 0
    elapsed = (now - session.started_at).total_seconds()
    if elapsed < 0:
        return 0
    return int(elapsed // 60)


def _system_end_insufficient(
    session: ConsultationSession,
    now: datetime,
) -> ConsultationSession:
    session.status = ConsultationSession.Status.COMPLETED
    session.ended_at = now
    session.ended_by = ConsultationSession.EndedBy.SYSTEM
    session.end_reason = ConsultationSession.EndReason.INSUFFICIENT_BALANCE
    session.save(
        update_fields=[
            "status",
            "ended_at",
            "ended_by",
            "end_reason",
            "billed_minutes",
            "total_billed",
        ]
    )
    return session


@transaction.atomic
def bill_session(
    session: ConsultationSession,
    now: datetime | None = None,
    *,
    end_if_insufficient: bool = True,
) -> ConsultationSession:
    """
    Charge each newly completed minute once.

    Ledger reference = "{session_id}:{minute_number}" so the same minute
    cannot be charged twice. If the next minute cannot be paid, optionally
    end the session as system / insufficient_balance.
    """
    now = _now(now)
    session = (
        ConsultationSession.objects.select_for_update()
        .select_related("user")
        .get(pk=session.pk)
    )

    if session.status != ConsultationSession.Status.IN_PROGRESS:
        return session
    if not session.started_at:
        return session

    target = _completed_minutes(session, now)
    if target <= session.billed_minutes:
        return session

    wallet = wallet_services.get_or_create_wallet(session.user)
    wallet = Wallet.objects.select_for_update().get(pk=wallet.pk)

    for minute in range(session.billed_minutes + 1, target + 1):
        reference = f"{session.id}:{minute}"
        try:
            wallet_services.debit_wallet(
                wallet,
                session.rate_per_minute,
                reference=reference,
                type=WalletLedger.EntryType.SESSION_CHARGE,
            )
        except InsufficientBalance:
            if end_if_insufficient:
                return _system_end_insufficient(session, now)
            break
        except IntegrityError:
            # Same minute already in ledger (duplicate bill call) — treat as done
            pass

        session.billed_minutes = minute
        session.total_billed = (
            Decimal(session.billed_minutes) * session.rate_per_minute
        )
        session.save(update_fields=["billed_minutes", "total_billed"])
        wallet.refresh_from_db()

    return session


@transaction.atomic
def trigger_billing(
    session_id: int,
    actor: User,
    now: datetime | None = None,
) -> ConsultationSession:
    """Periodic billing endpoint helper. User or assigned provider may call."""
    session = (
        ConsultationSession.objects.select_for_update()
        .get(pk=session_id)
    )
    is_user = actor.id == session.user_id
    is_provider = (
        session.provider_id is not None and actor.id == session.provider_id
    )
    if not (is_user or is_provider):
        raise SessionPermissionDenied(
            "Only the session user or assigned provider can trigger billing."
        )
    if session.status != ConsultationSession.Status.IN_PROGRESS:
        raise InvalidStateTransition(
            f"Cannot bill session: current status is '{session.status}', "
            f"expected 'in_progress'."
        )
    return bill_session(session, now=now, end_if_insufficient=True)


def create_session(user: User, now: datetime | None = None) -> ConsultationSession:
    if user.role != User.Role.USER:
        raise SessionPermissionDenied("Only USER role can create a session.")

    rate = Decimal(settings.SESSION_RATE_PER_MINUTE)
    return ConsultationSession.objects.create(
        user=user,
        status=ConsultationSession.Status.UNASSIGNED,
        rate_per_minute=rate,
    )


@transaction.atomic
def assign_provider(
    session_id: int,
    provider_id: int,
    actor: User,
    now: datetime | None = None,
) -> ConsultationSession:
    """
    Move unassigned -> assigned.

    Allowed by: the session's user (they pick a provider).
    """
    session = (
        ConsultationSession.objects.select_for_update()
        .get(pk=session_id)
    )
    if actor.id != session.user_id:
        raise SessionPermissionDenied("Only the session user can assign a provider.")

    try:
        provider = User.objects.get(pk=provider_id, role=User.Role.PROVIDER)
    except User.DoesNotExist as exc:
        raise InvalidStateTransition(
            "provider_id must belong to an existing PROVIDER user."
        ) from exc

    _require_transition(
        session,
        ConsultationSession.Status.ASSIGNED,
        action="assign",
        expected_current=ConsultationSession.Status.UNASSIGNED,
    )
    session.provider = provider
    session.status = ConsultationSession.Status.ASSIGNED
    session.save(update_fields=["provider", "status"])
    return session


@transaction.atomic
def accept_session(
    session_id: int,
    provider: User,
    now: datetime | None = None,
) -> ConsultationSession:
    session = (
        ConsultationSession.objects.select_for_update()
        .get(pk=session_id)
    )
    if provider.role != User.Role.PROVIDER or provider.id != session.provider_id:
        raise SessionPermissionDenied(
            "Only the assigned provider can accept this session."
        )

    _require_transition(
        session,
        ConsultationSession.Status.ACCEPTED_BY_PROVIDER,
        action="accept",
        expected_current=ConsultationSession.Status.ASSIGNED,
    )
    session.status = ConsultationSession.Status.ACCEPTED_BY_PROVIDER
    session.save(update_fields=["status"])
    return session


@transaction.atomic
def start_session(
    session_id: int,
    user: User,
    now: datetime | None = None,
) -> ConsultationSession:
    now = _now(now)
    session = (
        ConsultationSession.objects.select_for_update()
        .get(pk=session_id)
    )
    if user.id != session.user_id:
        raise SessionPermissionDenied("Only the session user can start this session.")

    _require_transition(
        session,
        ConsultationSession.Status.IN_PROGRESS,
        action="start",
        expected_current=ConsultationSession.Status.ACCEPTED_BY_PROVIDER,
    )

    # Freeze rate at start (copy from settings if somehow still zero)
    if session.rate_per_minute <= 0:
        session.rate_per_minute = Decimal(settings.SESSION_RATE_PER_MINUTE)

    min_balance = (
        Decimal(settings.SESSION_MIN_BALANCE_MINUTES) * session.rate_per_minute
    )
    wallet = wallet_services.get_or_create_wallet(session.user)
    wallet = Wallet.objects.select_for_update().get(pk=wallet.pk)
    if wallet.balance < min_balance:
        raise InsufficientBalanceToStart(
            f"Insufficient balance to start (need ₹{min_balance})."
        )

    if (
        ConsultationSession.objects.filter(
            user=session.user,
            status=ConsultationSession.Status.IN_PROGRESS,
        )
        .exclude(pk=session.pk)
        .exists()
    ):
        raise InvalidStateTransition(
            "Cannot start session: you already have an in_progress session."
        )

    session.status = ConsultationSession.Status.IN_PROGRESS
    session.started_at = now
    session.billed_minutes = 0
    try:
        session.save(
            update_fields=["status", "rate_per_minute", "started_at", "billed_minutes"]
        )
    except IntegrityError as exc:
        raise InvalidStateTransition(
            "Cannot start session: you already have an in_progress session."
        ) from exc
    return session


@transaction.atomic
def end_session(
    session_id: int,
    actor: User,
    now: datetime | None = None,
) -> ConsultationSession:
    now = _now(now)
    session = (
        ConsultationSession.objects.select_for_update()
        .get(pk=session_id)
    )

    is_user = actor.id == session.user_id
    is_provider = (
        session.provider_id is not None and actor.id == session.provider_id
    )
    if not (is_user or is_provider):
        raise SessionPermissionDenied(
            "Only the session user or assigned provider can end this session."
        )

    _require_transition(
        session,
        ConsultationSession.Status.COMPLETED,
        action="end",
        expected_current=ConsultationSession.Status.IN_PROGRESS,
    )

    # Final billing pass for completed minutes
    session = bill_session(session, now=now, end_if_insufficient=True)

    # Billing may have already completed the session (system / insufficient)
    if session.status == ConsultationSession.Status.COMPLETED:
        return session

    session.status = ConsultationSession.Status.COMPLETED
    session.ended_at = now
    if is_user:
        session.ended_by = ConsultationSession.EndedBy.USER
        session.end_reason = ConsultationSession.EndReason.USER_ENDED
    else:
        session.ended_by = ConsultationSession.EndedBy.PROVIDER
        session.end_reason = ConsultationSession.EndReason.PROVIDER_ENDED

    session.save(
        update_fields=[
            "status",
            "ended_at",
            "ended_by",
            "end_reason",
            "billed_minutes",
            "total_billed",
        ]
    )
    return session


@transaction.atomic
def cancel_session(
    session_id: int,
    user: User,
    now: datetime | None = None,
) -> ConsultationSession:
    now = _now(now)
    session = (
        ConsultationSession.objects.select_for_update()
        .get(pk=session_id)
    )
    if user.id != session.user_id:
        raise SessionPermissionDenied("Only the session user can cancel this session.")

    _require_transition(
        session,
        ConsultationSession.Status.CANCELLED,
        action="cancel",
    )
    session.status = ConsultationSession.Status.CANCELLED
    session.ended_at = now
    session.ended_by = ConsultationSession.EndedBy.USER
    session.end_reason = ConsultationSession.EndReason.CANCELLED
    session.save(update_fields=["status", "ended_at", "ended_by", "end_reason"])
    return session


def get_session(session_id: int) -> ConsultationSession:
    return ConsultationSession.objects.select_related("user", "provider").get(
        pk=session_id
    )


def assert_can_view(session: ConsultationSession, viewer: User) -> None:
    if viewer.id == session.user_id:
        return
    if session.provider_id and viewer.id == session.provider_id:
        return
    raise SessionPermissionDenied("You cannot view this session.")


def list_sessions_for(viewer: User):
    qs = ConsultationSession.objects.select_related("user", "provider")
    if viewer.role == User.Role.PROVIDER:
        return qs.filter(provider=viewer)
    return qs.filter(user=viewer)
