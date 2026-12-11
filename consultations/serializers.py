from rest_framework import serializers

from accounts.models import User

from .models import ConsultationSession


class ConsultationSessionSerializer(serializers.ModelSerializer):
    class Meta:
        model = ConsultationSession
        fields = (
            "id",
            "user",
            "provider",
            "status",
            "rate_per_minute",
            "started_at",
            "ended_at",
            "billed_minutes",
            "total_billed",
            "ended_by",
            "end_reason",
            "created_at",
        )
        read_only_fields = fields


class AssignProviderSerializer(serializers.Serializer):
    provider_id = serializers.IntegerField()

    def validate_provider_id(self, value: int) -> int:
        if not User.objects.filter(pk=value, role=User.Role.PROVIDER).exists():
            raise serializers.ValidationError(
                "provider_id must be an existing user with role PROVIDER."
            )
        return value
