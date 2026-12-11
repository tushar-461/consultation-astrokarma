from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/", include("accounts.urls")),
    path("api/wallet/", include("wallet.urls")),
    # Session APIs live under /api/sessions/ (app folder is still "consultations")
    path("api/sessions/", include("consultations.urls")),
]
