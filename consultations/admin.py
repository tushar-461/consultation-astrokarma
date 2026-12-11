from django.contrib import admin

from .models import ConsultationSession


@admin.register(ConsultationSession)
class ConsultationSessionAdmin(admin.ModelAdmin):
    list_display = (
        "id",
        "user",
        "provider",
        "status",
        "rate_per_minute",
        "billed_minutes",
        "total_billed",
        "started_at",
        "ended_at",
        "ended_by",
        "end_reason",
        "created_at",
    )
    list_filter = ("status", "ended_by", "end_reason")
    search_fields = ("user__username", "provider__username")
