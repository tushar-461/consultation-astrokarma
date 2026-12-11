from django.conf import settings
from rest_framework.permissions import BasePermission


class HasWebhookSecret(BasePermission):
    """
    Mock payment webhook auth.

    Caller must send header: X-Webhook-Secret: <settings.WEBHOOK_SECRET>
    """

    message = "Invalid or missing X-Webhook-Secret header."

    def has_permission(self, request, view) -> bool:
        expected = getattr(settings, "WEBHOOK_SECRET", "")
        provided = request.headers.get("X-Webhook-Secret", "")
        return bool(expected) and provided == expected
