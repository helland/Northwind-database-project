"""Admin for purchases and the stock ledger. They can only be looked at here."""

from __future__ import annotations

from django.contrib import admin

from main.admin import ReadOnly

from .models import Purchase, PurchaseLine, StockMovement


class PurchaseLineInline(ReadOnly, admin.TabularInline):
    model = PurchaseLine


@admin.register(Purchase)
class PurchaseAdmin(ReadOnly, admin.ModelAdmin):
    list_display = ("pk", "supplier", "origin", "ordered_on", "expected_on", "closed_on")
    list_select_related = ("supplier",)
    list_filter = ("origin",)
    inlines = (PurchaseLineInline,)


@admin.register(StockMovement)
class StockMovementAdmin(ReadOnly, admin.ModelAdmin):
    list_display = ("moved_on", "product", "quantity", "reason", "moved_by")
    list_select_related = ("product", "moved_by")
    list_filter = ("reason",)
    search_fields = ("product__product_name",)
