from decimal import Decimal

from django.conf import settings
from django.test import TestCase
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from accounts.models import User

from .exceptions import InsufficientBalance, InvalidRecharge
from .models import RechargeTransaction, Wallet, WalletLedger
from . import services


class WalletServiceTests(TestCase):
    def setUp(self) -> None:
        self.user = User.objects.create_user(
            username="alice",
            password="secret123",
            role=User.Role.USER,
        )

    def test_get_or_create_wallet(self) -> None:
        wallet = services.get_or_create_wallet(self.user)
        self.assertEqual(wallet.balance, Decimal("0.00"))
        again = services.get_or_create_wallet(self.user)
        self.assertEqual(wallet.pk, again.pk)

    def test_initiate_recharge_rejects_non_positive_amount(self) -> None:
        with self.assertRaises(InvalidRecharge):
            services.initiate_recharge(self.user, Decimal("0"))
        with self.assertRaises(InvalidRecharge):
            services.initiate_recharge(self.user, Decimal("-10"))

    def test_successful_callback_credits_once(self) -> None:
        txn = services.initiate_recharge(self.user, Decimal("100.00"))
        result = services.complete_recharge_callback(
            txn.reference,
            RechargeTransaction.Status.SUCCESS,
        )
        wallet = Wallet.objects.get(user=self.user)
        self.assertEqual(result.status, RechargeTransaction.Status.SUCCESS)
        self.assertEqual(wallet.balance, Decimal("100.00"))
        self.assertEqual(
            WalletLedger.objects.filter(
                type=WalletLedger.EntryType.RECHARGE,
                reference=txn.reference,
            ).count(),
            1,
        )

    def test_duplicate_callback_credits_only_once(self) -> None:
        txn = services.initiate_recharge(self.user, Decimal("50.00"))
        services.complete_recharge_callback(
            txn.reference,
            RechargeTransaction.Status.SUCCESS,
        )
        services.complete_recharge_callback(
            txn.reference,
            RechargeTransaction.Status.SUCCESS,
        )
        wallet = Wallet.objects.get(user=self.user)
        self.assertEqual(wallet.balance, Decimal("50.00"))
        self.assertEqual(
            WalletLedger.objects.filter(reference=txn.reference).count(),
            1,
        )

    def test_failed_callback_does_not_credit(self) -> None:
        txn = services.initiate_recharge(self.user, Decimal("75.00"))
        result = services.complete_recharge_callback(
            txn.reference,
            RechargeTransaction.Status.FAILED,
        )
        wallet = services.get_or_create_wallet(self.user)
        self.assertEqual(result.status, RechargeTransaction.Status.FAILED)
        self.assertEqual(wallet.balance, Decimal("0.00"))
        self.assertEqual(WalletLedger.objects.count(), 0)

    def test_failed_then_success_is_rejected(self) -> None:
        txn = services.initiate_recharge(self.user, Decimal("40.00"))
        services.complete_recharge_callback(
            txn.reference,
            RechargeTransaction.Status.FAILED,
        )
        with self.assertRaises(InvalidRecharge):
            services.complete_recharge_callback(
                txn.reference,
                RechargeTransaction.Status.SUCCESS,
            )
        wallet = services.get_or_create_wallet(self.user)
        self.assertEqual(wallet.balance, Decimal("0.00"))

    def test_debit_wallet_never_goes_negative(self) -> None:
        wallet = services.get_or_create_wallet(self.user)
        wallet.balance = Decimal("30.00")
        wallet.save(update_fields=["balance"])

        with self.assertRaises(InsufficientBalance):
            services.debit_wallet(
                wallet,
                Decimal("50.00"),
                reference="1:1",
                type=WalletLedger.EntryType.SESSION_CHARGE,
            )

        wallet.refresh_from_db()
        self.assertEqual(wallet.balance, Decimal("30.00"))
        self.assertEqual(WalletLedger.objects.count(), 0)

    def test_debit_wallet_success(self) -> None:
        wallet = services.get_or_create_wallet(self.user)
        wallet.balance = Decimal("100.00")
        wallet.save(update_fields=["balance"])

        entry = services.debit_wallet(
            wallet,
            Decimal("50.00"),
            reference="1:1",
            type=WalletLedger.EntryType.SESSION_CHARGE,
        )
        wallet.refresh_from_db()
        self.assertEqual(wallet.balance, Decimal("50.00"))
        self.assertEqual(entry.amount, Decimal("-50.00"))
        self.assertEqual(entry.balance_after, Decimal("50.00"))


class WalletAPITests(TestCase):
    def setUp(self) -> None:
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="bob",
            password="secret123",
            role=User.Role.USER,
        )
        self.token = Token.objects.create(user=self.user)
        self.provider = User.objects.create_user(
            username="doc",
            password="secret123",
            role=User.Role.PROVIDER,
        )
        self.provider_token = Token.objects.create(user=self.provider)

    def _auth(self, token: Token | None = None) -> None:
        self.client.credentials(
            HTTP_AUTHORIZATION=f"Token {(token or self.token).key}"
        )

    def test_balance_view(self) -> None:
        self._auth()
        response = self.client.get("/api/wallet/")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(Decimal(response.data["balance"]), Decimal("0.00"))

    def test_balance_view_rejects_provider(self) -> None:
        self._auth(self.provider_token)
        response = self.client.get("/api/wallet/")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_recharge_initiation(self) -> None:
        self._auth()
        response = self.client.post(
            "/api/wallet/recharge/",
            {"amount": "200.00"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data["status"], "pending")
        self.assertIn("reference", response.data)
        self.assertEqual(Decimal(response.data["amount"]), Decimal("200.00"))

    def test_invalid_amount_rejected(self) -> None:
        self._auth()
        response = self.client.post(
            "/api/wallet/recharge/",
            {"amount": "0"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_callback_success_and_duplicate(self) -> None:
        self._auth()
        start = self.client.post(
            "/api/wallet/recharge/",
            {"amount": "100.00"},
            format="json",
        )
        reference = start.data["reference"]

        # webhook does not use user token
        self.client.credentials()
        headers = {"HTTP_X_WEBHOOK_SECRET": settings.WEBHOOK_SECRET}

        first = self.client.post(
            "/api/wallet/recharge/callback/",
            {"reference": reference, "status": "success"},
            format="json",
            **headers,
        )
        self.assertEqual(first.status_code, status.HTTP_200_OK)
        self.assertEqual(first.data["status"], "success")

        second = self.client.post(
            "/api/wallet/recharge/callback/",
            {"reference": reference, "status": "success"},
            format="json",
            **headers,
        )
        self.assertEqual(second.status_code, status.HTTP_200_OK)

        wallet = Wallet.objects.get(user=self.user)
        self.assertEqual(wallet.balance, Decimal("100.00"))
        self.assertEqual(
            WalletLedger.objects.filter(reference=reference).count(),
            1,
        )

    def test_callback_unknown_reference_404(self) -> None:
        response = self.client.post(
            "/api/wallet/recharge/callback/",
            {"reference": "does-not-exist", "status": "success"},
            format="json",
            HTTP_X_WEBHOOK_SECRET=settings.WEBHOOK_SECRET,
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)

    def test_callback_rejects_bad_secret(self) -> None:
        response = self.client.post(
            "/api/wallet/recharge/callback/",
            {"reference": "x", "status": "success"},
            format="json",
            HTTP_X_WEBHOOK_SECRET="wrong",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
