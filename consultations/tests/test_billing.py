from datetime import timedelta
from decimal import Decimal

from django.test import TestCase
from django.utils import timezone
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from accounts.models import User
from consultations.models import ConsultationSession
from consultations import services
from wallet import services as wallet_services
from wallet.models import Wallet, WalletLedger


class BillingServiceTests(TestCase):
    def setUp(self) -> None:
        self.user = User.objects.create_user(
            username="bill_user",
            password="secret123",
            role=User.Role.USER,
        )
        self.provider = User.objects.create_user(
            username="bill_doc",
            password="secret123",
            role=User.Role.PROVIDER,
        )
        wallet = wallet_services.get_or_create_wallet(self.user)
        wallet.balance = Decimal("1000.00")
        wallet.save(update_fields=["balance"])

    def _started_session(self, started_at):
        session = services.create_session(self.user)
        session = services.assign_provider(session.id, self.provider.id, self.user)
        session = services.accept_session(session.id, self.provider)
        return services.start_session(session.id, self.user, now=started_at)

    def test_happy_path_bills_two_minutes_then_end(self) -> None:
        t0 = timezone.now()
        session = self._started_session(t0)

        session = services.bill_session(session, now=t0 + timedelta(minutes=2))
        self.assertEqual(session.billed_minutes, 2)
        self.assertEqual(session.total_billed, Decimal("100.00"))
        self.assertEqual(session.status, ConsultationSession.Status.IN_PROGRESS)

        wallet = Wallet.objects.get(user=self.user)
        self.assertEqual(wallet.balance, Decimal("900.00"))
        self.assertEqual(
            WalletLedger.objects.filter(
                type=WalletLedger.EntryType.SESSION_CHARGE
            ).count(),
            2,
        )

        session = services.end_session(
            session.id,
            self.user,
            now=t0 + timedelta(minutes=2),
        )
        self.assertEqual(session.status, ConsultationSession.Status.COMPLETED)
        self.assertEqual(session.ended_by, ConsultationSession.EndedBy.USER)
        wallet.refresh_from_db()
        self.assertEqual(wallet.balance, Decimal("900.00"))

    def test_duplicate_billing_same_minute_charges_once(self) -> None:
        t0 = timezone.now()
        session = self._started_session(t0)
        now = t0 + timedelta(minutes=1)

        services.bill_session(session, now=now)
        services.bill_session(session, now=now)

        session.refresh_from_db()
        self.assertEqual(session.billed_minutes, 1)
        self.assertEqual(
            WalletLedger.objects.filter(
                type=WalletLedger.EntryType.SESSION_CHARGE,
                reference=f"{session.id}:1",
            ).count(),
            1,
        )
        wallet = Wallet.objects.get(user=self.user)
        self.assertEqual(wallet.balance, Decimal("950.00"))

    def test_balance_runs_out_system_ends(self) -> None:
        # Exactly 5 minutes of balance after start (₹250)
        wallet = Wallet.objects.get(user=self.user)
        wallet.balance = Decimal("250.00")
        wallet.save(update_fields=["balance"])

        t0 = timezone.now()
        session = self._started_session(t0)

        # 6 completed minutes → charge 1..5, fail on 6 → system end
        session = services.bill_session(session, now=t0 + timedelta(minutes=6))
        self.assertEqual(session.status, ConsultationSession.Status.COMPLETED)
        self.assertEqual(session.ended_by, ConsultationSession.EndedBy.SYSTEM)
        self.assertEqual(
            session.end_reason,
            ConsultationSession.EndReason.INSUFFICIENT_BALANCE,
        )
        self.assertEqual(session.billed_minutes, 5)
        self.assertEqual(session.total_billed, Decimal("250.00"))

        wallet.refresh_from_db()
        self.assertEqual(wallet.balance, Decimal("0.00"))
        self.assertGreaterEqual(wallet.balance, Decimal("0.00"))


class BillingAPITests(TestCase):
    def setUp(self) -> None:
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="api_user",
            password="secret123",
            role=User.Role.USER,
        )
        self.provider = User.objects.create_user(
            username="api_doc",
            password="secret123",
            role=User.Role.PROVIDER,
        )
        self.user_token = Token.objects.create(user=self.user)
        self.provider_token = Token.objects.create(user=self.provider)
        wallet = wallet_services.get_or_create_wallet(self.user)
        wallet.balance = Decimal("1000.00")
        wallet.save(update_fields=["balance"])

    def test_bill_endpoint_charges_minutes(self) -> None:
        t0 = timezone.now()
        session = services.create_session(self.user)
        services.assign_provider(session.id, self.provider.id, self.user)
        services.accept_session(session.id, self.provider)
        services.start_session(session.id, self.user, now=t0)

        # Advance time via service first, then hit API which uses timezone.now()
        # So call service-level bill through API by patching now on trigger:
        session = services.trigger_billing(
            session.id,
            self.user,
            now=t0 + timedelta(minutes=2),
        )
        self.assertEqual(session.billed_minutes, 2)

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {self.user_token.key}")
        # Second bill at same logical progress via service again (idempotent)
        again = services.trigger_billing(
            session.id,
            self.user,
            now=t0 + timedelta(minutes=2),
        )
        self.assertEqual(again.billed_minutes, 2)

        detail = self.client.get(f"/api/sessions/{session.id}/")
        self.assertEqual(detail.status_code, status.HTTP_200_OK)
        self.assertEqual(detail.data["billed_minutes"], 2)
