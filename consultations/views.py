from rest_framework import status
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsProvider, IsUser

from .exceptions import (
    InsufficientBalanceToStart,
    InvalidStateTransition,
    SessionPermissionDenied,
)
from .models import ConsultationSession
from .serializers import AssignProviderSerializer, ConsultationSessionSerializer
from . import services


def _error(message: str, http_status: int) -> Response:
    return Response({"detail": message}, status=http_status)


class SessionListCreateView(APIView):
    """
    GET  /api/sessions/  — list own sessions
    POST /api/sessions/  — USER creates a session (unassigned)
    """

    def get_permissions(self):
        if self.request.method == "POST":
            return [IsUser()]
        return [IsAuthenticated()]

    def get(self, request: Request) -> Response:
        qs = services.list_sessions_for(request.user)
        return Response(ConsultationSessionSerializer(qs, many=True).data)

    def post(self, request: Request) -> Response:
        try:
            session = services.create_session(request.user)
        except SessionPermissionDenied as exc:
            return _error(exc.message, status.HTTP_403_FORBIDDEN)
        return Response(
            ConsultationSessionSerializer(session).data,
            status=status.HTTP_201_CREATED,
        )


class SessionDetailView(APIView):
    """GET /api/sessions/{id}/"""

    permission_classes = [IsAuthenticated]

    def get(self, request: Request, session_id: int) -> Response:
        try:
            session = services.get_session(session_id)
            services.assert_can_view(session, request.user)
        except ConsultationSession.DoesNotExist:
            return _error("Session not found.", status.HTTP_404_NOT_FOUND)
        except SessionPermissionDenied as exc:
            return _error(exc.message, status.HTTP_403_FORBIDDEN)
        return Response(ConsultationSessionSerializer(session).data)


class SessionAssignView(APIView):
    """
    POST /api/sessions/{id}/assign/  { "provider_id": <id> }

    Who can call: the session's USER (they choose a provider).
    """

    permission_classes = [IsUser]

    def post(self, request: Request, session_id: int) -> Response:
        serializer = AssignProviderSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            session = services.assign_provider(
                session_id=session_id,
                provider_id=serializer.validated_data["provider_id"],
                actor=request.user,
            )
        except ConsultationSession.DoesNotExist:
            return _error("Session not found.", status.HTTP_404_NOT_FOUND)
        except SessionPermissionDenied as exc:
            return _error(exc.message, status.HTTP_403_FORBIDDEN)
        except InvalidStateTransition as exc:
            return _error(exc.message, status.HTTP_400_BAD_REQUEST)
        return Response(ConsultationSessionSerializer(session).data)


class SessionAcceptView(APIView):
    """POST /api/sessions/{id}/accept/ — assigned PROVIDER only."""

    permission_classes = [IsProvider]

    def post(self, request: Request, session_id: int) -> Response:
        try:
            session = services.accept_session(session_id, request.user)
        except ConsultationSession.DoesNotExist:
            return _error("Session not found.", status.HTTP_404_NOT_FOUND)
        except SessionPermissionDenied as exc:
            return _error(exc.message, status.HTTP_403_FORBIDDEN)
        except InvalidStateTransition as exc:
            return _error(exc.message, status.HTTP_400_BAD_REQUEST)
        return Response(ConsultationSessionSerializer(session).data)


class SessionStartView(APIView):
    """POST /api/sessions/{id}/start/ — session USER only."""

    permission_classes = [IsUser]

    def post(self, request: Request, session_id: int) -> Response:
        try:
            session = services.start_session(session_id, request.user)
        except ConsultationSession.DoesNotExist:
            return _error("Session not found.", status.HTTP_404_NOT_FOUND)
        except SessionPermissionDenied as exc:
            return _error(exc.message, status.HTTP_403_FORBIDDEN)
        except InsufficientBalanceToStart as exc:
            return _error(exc.message, status.HTTP_400_BAD_REQUEST)
        except InvalidStateTransition as exc:
            return _error(exc.message, status.HTTP_400_BAD_REQUEST)
        return Response(ConsultationSessionSerializer(session).data)


class SessionEndView(APIView):
    """POST /api/sessions/{id}/end/ — session USER or assigned PROVIDER."""

    permission_classes = [IsAuthenticated]

    def post(self, request: Request, session_id: int) -> Response:
        try:
            session = services.end_session(session_id, request.user)
        except ConsultationSession.DoesNotExist:
            return _error("Session not found.", status.HTTP_404_NOT_FOUND)
        except SessionPermissionDenied as exc:
            return _error(exc.message, status.HTTP_403_FORBIDDEN)
        except InvalidStateTransition as exc:
            return _error(exc.message, status.HTTP_400_BAD_REQUEST)
        return Response(ConsultationSessionSerializer(session).data)


class SessionBillView(APIView):
    """
    POST /api/sessions/{id}/bill/ — charge completed minutes.

    Callable by the session USER or assigned PROVIDER while in_progress.
    If the next minute cannot be paid, the session is completed by system.
    """

    permission_classes = [IsAuthenticated]

    def post(self, request: Request, session_id: int) -> Response:
        try:
            session = services.trigger_billing(session_id, request.user)
        except ConsultationSession.DoesNotExist:
            return _error("Session not found.", status.HTTP_404_NOT_FOUND)
        except SessionPermissionDenied as exc:
            return _error(exc.message, status.HTTP_403_FORBIDDEN)
        except InvalidStateTransition as exc:
            return _error(exc.message, status.HTTP_400_BAD_REQUEST)
        return Response(ConsultationSessionSerializer(session).data)


class SessionCancelView(APIView):
    """POST /api/sessions/{id}/cancel/ — session USER, before start."""

    permission_classes = [IsUser]

    def post(self, request: Request, session_id: int) -> Response:
        try:
            session = services.cancel_session(session_id, request.user)
        except ConsultationSession.DoesNotExist:
            return _error("Session not found.", status.HTTP_404_NOT_FOUND)
        except SessionPermissionDenied as exc:
            return _error(exc.message, status.HTTP_403_FORBIDDEN)
        except InvalidStateTransition as exc:
            return _error(exc.message, status.HTTP_400_BAD_REQUEST)
        return Response(ConsultationSessionSerializer(session).data)
