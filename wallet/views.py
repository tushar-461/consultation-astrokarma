from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.permissions import IsUser

from .exceptions import InsufficientBalance, InvalidRecharge
from .models import RechargeTransaction
from .permissions import HasWebhookSecret
from .serializers import (
    InitiateRechargeSerializer,
    RechargeCallbackSerializer,
    RechargeTransactionSerializer,
    WalletBalanceSerializer,
)
from . import services


class WalletBalanceView(APIView):
    """GET /api/wallet/ — current balance for the logged-in USER."""

    permission_classes = [IsUser]

    def get(self, request: Request) -> Response:
        wallet = services.get_or_create_wallet(request.user)
        return Response(WalletBalanceSerializer(wallet).data)


class InitiateRechargeView(APIView):
    """POST /api/wallet/recharge/ — start a pending mock recharge."""

    permission_classes = [IsUser]

    def post(self, request: Request) -> Response:
        serializer = InitiateRechargeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            txn = services.initiate_recharge(
                request.user,
                serializer.validated_data["amount"],
            )
        except InvalidRecharge as exc:
            return Response(
                {"detail": exc.message},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(
            RechargeTransactionSerializer(txn).data,
            status=status.HTTP_201_CREATED,
        )


class RechargeCallbackView(APIView):
    """
    POST /api/wallet/recharge/callback/ — mock payment webhook.

    Auth: header X-Webhook-Secret must match settings.WEBHOOK_SECRET.
    Calling success twice for the same reference credits the wallet only once.
    """

    permission_classes = [HasWebhookSecret]
    authentication_classes = []  # webhook uses shared secret, not user token

    def post(self, request: Request) -> Response:
        serializer = RechargeCallbackSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            txn = services.complete_recharge_callback(
                reference=serializer.validated_data["reference"],
                status=serializer.validated_data["status"],
            )
        except RechargeTransaction.DoesNotExist:
            return Response(
                {"detail": "Recharge reference not found."},
                status=status.HTTP_404_NOT_FOUND,
            )
        except InvalidRecharge as exc:
            return Response(
                {"detail": exc.message},
                status=status.HTTP_400_BAD_REQUEST,
            )
        except InsufficientBalance as exc:
            return Response(
                {"detail": exc.message},
                status=status.HTTP_400_BAD_REQUEST,
            )

        return Response(
            RechargeTransactionSerializer(txn).data,
            status=status.HTTP_200_OK,
        )
