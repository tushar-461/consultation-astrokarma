from decimal import Decimal

from rest_framework import serializers

from .models import RechargeTransaction, Wallet


class WalletBalanceSerializer(serializers.ModelSerializer):
    class Meta:
        model = Wallet
        fields = ("balance",)


class InitiateRechargeSerializer(serializers.Serializer):
    amount = serializers.DecimalField(max_digits=12, decimal_places=2)

    def validate_amount(self, value: Decimal) -> Decimal:
        if value <= 0:
            raise serializers.ValidationError("Amount must be greater than zero.")
        return value


class RechargeTransactionSerializer(serializers.ModelSerializer):
    class Meta:
        model = RechargeTransaction
        fields = (
            "reference",
            "amount",
            "status",
            "created_at",
            "completed_at",
        )


class RechargeCallbackSerializer(serializers.Serializer):
    reference = serializers.CharField(max_length=64)
    status = serializers.ChoiceField(
        choices=[
            RechargeTransaction.Status.SUCCESS,
            RechargeTransaction.Status.FAILED,
        ]
    )
