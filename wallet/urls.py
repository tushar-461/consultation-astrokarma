from django.urls import path

from .views import InitiateRechargeView, RechargeCallbackView, WalletBalanceView

urlpatterns = [
    path("", WalletBalanceView.as_view(), name="wallet-balance"),
    path("recharge/", InitiateRechargeView.as_view(), name="wallet-recharge"),
    path(
        "recharge/callback/",
        RechargeCallbackView.as_view(),
        name="wallet-recharge-callback",
    ),
]
