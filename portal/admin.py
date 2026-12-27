"""Admin for the customer portal. Quotes can only be looked at here."""

from __future__ import annotations

from django.contrib import admin
from django.db.models import Model
from django.http import HttpRequest

from main.admin import ReadOnly

from .models import CustomerAccess, Quote, QuoteLine


@admin.register(CustomerAccess)
class CustomerAccessAdmin(admin.ModelAdmin):
    """Access is given with a link on the site. Here it can only be taken away."""

    list_display = ("customer", "user", "invited_by", "invited_at")
    list_select_related = ("customer", "user", "invited_by")
    search_fields = ("customer__company_name", "user__username")

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_change_permission(self, request: HttpRequest, obj: Model | None = None) -> bool:
        return False


class QuoteLineInline(ReadOnly, admin.TabularInline):
    model = QuoteLine


@admin.register(Quote)
class QuoteAdmin(ReadOnly, admin.ModelAdmin):
    list_display = ("pk", "customer", "status", "requested_at", "valid_until")
    list_select_related = ("customer",)
    list_filter = ("status",)
    inlines = (QuoteLineInline,)
