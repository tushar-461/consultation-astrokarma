from decimal import Decimal

from django.conf import settings
from django.test import TestCase, override_settings
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from accounts.models import User
from consultations.models import ConsultationSession
from consultations import services
from wallet import services as wallet_services


class SessionStateMachineAPITests(TestCase):
    def setUp(self) -> None:
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="alice",
            password="secret123",
            role=User.Role.USER,
        )
        self.other_user = User.objects.create_user(
            username="carol",
            password="secret123",
            role=User.Role.USER,
        )
        self.provider = User.objects.create_user(
            username="doc",
            password="secret123",
            role=User.Role.PROVIDER,
        )
        self.other_provider = User.objects.create_user(
            username="doc2",
            password="secret123",
            role=User.Role.PROVIDER,
        )
        self.user_token = Token.objects.create(user=self.user)
        self.other_user_token = Token.objects.create(user=self.other_user)
        self.provider_token = Token.objects.create(user=self.provider)
        self.other_provider_token = Token.objects.create(user=self.other_provider)

    def _auth(self, token: Token) -> None:
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")

    def _credit(self, user: User, amount: str) -> None:
        wallet = wallet_services.get_or_create_wallet(user)
        wallet.balance = Decimal(amount)
        wallet.save(update_fields=["balance"])

    def _create_accepted_session(self) -> ConsultationSession:
        self._auth(self.user_token)
        created = self.client.post("/api/sessions/", {}, format="json")
        self.assertEqual(created.status_code, status.HTTP_201_CREATED)
        session_id = created.data["id"]

        assigned = self.client.post(
            f"/api/sessions/{session_id}/assign/",
            {"provider_id": self.provider.id},
            format="json",
        )
        self.assertEqual(assigned.status_code, status.HTTP_200_OK)

        self._auth(self.provider_token)
        accepted = self.client.post(f"/api/sessions/{session_id}/accept/", {}, format="json")
        self.assertEqual(accepted.status_code, status.HTTP_200_OK)
        return ConsultationSession.objects.get(pk=session_id)

    def test_insufficient_balance_blocks_start(self) -> None:
        # Rate 50, need 5 * 50 = 250. Put only 200.
        self._credit(self.user, "200.00")
        session = self._create_accepted_session()

        self._auth(self.user_token)
        response = self.client.post(f"/api/sessions/{session.id}/start/", {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("Insufficient balance to start", response.data["detail"])
        self.assertIn("₹250.00", response.data["detail"])

        session.refresh_from_db()
        self.assertEqual(session.status, ConsultationSession.Status.ACCEPTED_BY_PROVIDER)
        self.assertIsNone(session.started_at)

    def test_invalid_transition_end_before_start_returns_400(self) -> None:
        session = self._create_accepted_session()
        self._auth(self.user_token)
        response = self.client.post(f"/api/sessions/{session.id}/end/", {}, format="json")
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("Cannot end session", response.data["detail"])
        self.assertIn("accepted_by_provider", response.data["detail"])
        self.assertIn("in_progress", response.data["detail"])

    def test_wrong_role_access_returns_403(self) -> None:
        self._auth(self.user_token)
        created = self.client.post("/api/sessions/", {}, format="json")
        session_id = created.data["id"]
        self.client.post(
            f"/api/sessions/{session_id}/assign/",
            {"provider_id": self.provider.id},
            format="json",
        )

        # Wrong provider cannot accept
        self._auth(self.other_provider_token)
        accept = self.client.post(f"/api/sessions/{session_id}/accept/", {}, format="json")
        self.assertEqual(accept.status_code, status.HTTP_403_FORBIDDEN)

        # Provider cannot start (IsUser permission)
        self._auth(self.provider_token)
        self.client.post(f"/api/sessions/{session_id}/accept/", {}, format="json")
        start = self.client.post(f"/api/sessions/{session_id}/start/", {}, format="json")
        self.assertEqual(start.status_code, status.HTTP_403_FORBIDDEN)

        # Other user cannot view
        self._auth(self.other_user_token)
        detail = self.client.get(f"/api/sessions/{session_id}/")
        self.assertEqual(detail.status_code, status.HTTP_403_FORBIDDEN)

    def test_second_in_progress_session_rejected(self) -> None:
        self._credit(self.user, "1000.00")
        first = self._create_accepted_session()
        self._auth(self.user_token)
        start1 = self.client.post(f"/api/sessions/{first.id}/start/", {}, format="json")
        self.assertEqual(start1.status_code, status.HTTP_200_OK)
        self.assertEqual(start1.data["status"], "in_progress")

        second = self._create_accepted_session()
        self._auth(self.user_token)
        start2 = self.client.post(f"/api/sessions/{second.id}/start/", {}, format="json")
        self.assertEqual(start2.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("already have an in_progress session", start2.data["detail"])

        second.refresh_from_db()
        self.assertEqual(second.status, ConsultationSession.Status.ACCEPTED_BY_PROVIDER)

    def test_rate_frozen_after_start_even_if_settings_change(self) -> None:
        self._credit(self.user, "1000.00")
        session = self._create_accepted_session()
        original_rate = session.rate_per_minute
        self.assertEqual(original_rate, Decimal(settings.SESSION_RATE_PER_MINUTE))

        self._auth(self.user_token)
        with override_settings(SESSION_RATE_PER_MINUTE=Decimal("99.00")):
            start = self.client.post(f"/api/sessions/{session.id}/start/", {}, format="json")
            self.assertEqual(start.status_code, status.HTTP_200_OK)
            self.assertEqual(Decimal(start.data["rate_per_minute"]), original_rate)

            # Creating a NEW session under new settings gets the new rate
            created = self.client.post("/api/sessions/", {}, format="json")
            self.assertEqual(Decimal(created.data["rate_per_minute"]), Decimal("99.00"))

        session.refresh_from_db()
        self.assertEqual(session.rate_per_minute, original_rate)
        self.assertEqual(session.status, ConsultationSession.Status.IN_PROGRESS)

    def test_happy_path_user_end(self) -> None:
        self._credit(self.user, "1000.00")
        session = self._create_accepted_session()
        self._auth(self.user_token)
        start = self.client.post(f"/api/sessions/{session.id}/start/", {}, format="json")
        self.assertEqual(start.status_code, status.HTTP_200_OK)

        end = self.client.post(f"/api/sessions/{session.id}/end/", {}, format="json")
        self.assertEqual(end.status_code, status.HTTP_200_OK)
        self.assertEqual(end.data["status"], "completed")
        self.assertEqual(end.data["ended_by"], "user")
        self.assertIsNotNone(end.data["ended_at"])

    def test_provider_can_end(self) -> None:
        self._credit(self.user, "1000.00")
        session = self._create_accepted_session()
        self._auth(self.user_token)
        self.client.post(f"/api/sessions/{session.id}/start/", {}, format="json")

        self._auth(self.provider_token)
        end = self.client.post(f"/api/sessions/{session.id}/end/", {}, format="json")
        self.assertEqual(end.status_code, status.HTTP_200_OK)
        self.assertEqual(end.data["ended_by"], "provider")

    def test_cancel_before_start(self) -> None:
        self._auth(self.user_token)
        created = self.client.post("/api/sessions/", {}, format="json")
        session_id = created.data["id"]
        cancel = self.client.post(f"/api/sessions/{session_id}/cancel/", {}, format="json")
        self.assertEqual(cancel.status_code, status.HTTP_200_OK)
        self.assertEqual(cancel.data["status"], "cancelled")

    def test_list_own_sessions(self) -> None:
        self._auth(self.user_token)
        self.client.post("/api/sessions/", {}, format="json")
        self.client.post("/api/sessions/", {}, format="json")

        listed = self.client.get("/api/sessions/")
        self.assertEqual(listed.status_code, status.HTTP_200_OK)
        self.assertEqual(len(listed.data), 2)

        self._auth(self.other_user_token)
        other_list = self.client.get("/api/sessions/")
        self.assertEqual(other_list.data, [])

    def test_not_found_returns_404(self) -> None:
        self._auth(self.user_token)
        response = self.client.get("/api/sessions/99999/")
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)


class SessionServiceUnitTests(TestCase):
    def setUp(self) -> None:
        self.user = User.objects.create_user(
            username="u1",
            password="secret123",
            role=User.Role.USER,
        )
        self.provider = User.objects.create_user(
            username="p1",
            password="secret123",
            role=User.Role.PROVIDER,
        )

    def test_bill_session_hook_is_callable(self) -> None:
        session = services.create_session(self.user)
        # Should not raise even though billing is not implemented yet
        services.bill_session(session)

    def test_transitions_dict_is_source_of_truth(self) -> None:
        self.assertIn(
            ConsultationSession.Status.ASSIGNED,
            services.TRANSITIONS[ConsultationSession.Status.UNASSIGNED],
        )
        self.assertIn(
            ConsultationSession.Status.COMPLETED,
            services.TRANSITIONS[ConsultationSession.Status.IN_PROGRESS],
        )
        self.assertNotIn(
            ConsultationSession.Status.COMPLETED,
            services.TRANSITIONS[ConsultationSession.Status.ACCEPTED_BY_PROVIDER],
        )
