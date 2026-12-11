from rest_framework.permissions import BasePermission

from .models import User


class IsUser(BasePermission):
    """Allow only authenticated users with role=USER."""

    def has_permission(self, request, view) -> bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and getattr(request.user, "role", None) == User.Role.USER
        )


class IsProvider(BasePermission):
    """Allow only authenticated users with role=PROVIDER."""

    def has_permission(self, request, view) -> bool:
        return bool(
            request.user
            and request.user.is_authenticated
            and getattr(request.user, "role", None) == User.Role.PROVIDER
        )
