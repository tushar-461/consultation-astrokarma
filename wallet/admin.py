from django.contrib import admin

from .models import RechargeTransaction, Wallet, WalletLedger


@admin.register(Wallet)
class WalletAdmin(admin.ModelAdmin):
    list_display = ("id", "user", "balance")
    search_fields = ("user__username",)


@admin.register(RechargeTransaction)
class RechargeTransactionAdmin(admin.ModelAdmin):
    list_display = ("reference", "user", "amount", "status", "created_at", "completed_at")
    list_filter = ("status",)
    search_fields = ("reference", "user__username")


@admin.register(WalletLedger)
class WalletLedgerAdmin(admin.ModelAdmin):
    list_display = ("id", "wallet", "type", "amount", "reference", "balance_after", "created_at")
    list_filter = ("type",)
    search_fields = ("reference",)
