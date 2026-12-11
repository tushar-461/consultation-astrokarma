"""
Create one demo USER + one demo PROVIDER and print their auth tokens.

Usage:
    python manage.py seed_demo
"""

from django.core.management.base import BaseCommand
from rest_framework.authtoken.models import Token

from accounts.models import User
from wallet.services import get_or_create_wallet


class Command(BaseCommand):
    help = "Seed demo USER and PROVIDER accounts and print API tokens."

    def handle(self, *args, **options):
        user, user_created = User.objects.get_or_create(
            username="demo_user",
            defaults={
                "email": "demo_user@example.com",
                "role": User.Role.USER,
            },
        )
        if user_created:
            user.set_password("demo12345")
            user.save()
        else:
            user.role = User.Role.USER
            user.set_password("demo12345")
            user.save()

        provider, provider_created = User.objects.get_or_create(
            username="demo_provider",
            defaults={
                "email": "demo_provider@example.com",
                "role": User.Role.PROVIDER,
            },
        )
        if provider_created:
            provider.set_password("demo12345")
            provider.save()
        else:
            provider.role = User.Role.PROVIDER
            provider.set_password("demo12345")
            provider.save()

        get_or_create_wallet(user)

        user_token, _ = Token.objects.get_or_create(user=user)
        provider_token, _ = Token.objects.get_or_create(user=provider)

        self.stdout.write(self.style.SUCCESS("Demo accounts ready"))
        self.stdout.write("")
        self.stdout.write(f"USER username : demo_user")
        self.stdout.write(f"USER password : demo12345")
        self.stdout.write(f"USER id       : {user.id}")
        self.stdout.write(f"USER token    : {user_token.key}")
        self.stdout.write("")
        self.stdout.write(f"PROVIDER username : demo_provider")
        self.stdout.write(f"PROVIDER password : demo12345")
        self.stdout.write(f"PROVIDER id       : {provider.id}")
        self.stdout.write(f"PROVIDER token    : {provider_token.key}")
        self.stdout.write("")
        self.stdout.write("Auth header example:")
        self.stdout.write(f"  Authorization: Token {user_token.key}")
