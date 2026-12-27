"""Purchases from suppliers, and every change in the units in stock."""

from __future__ import annotations

from django.contrib.auth.models import User
from django.db import models
from django.db.models import F, Q
from django.urls import reverse
from django.utils import timezone

from main.models import Order, Origin, Product, Supplier


class StockStatus(models.TextChoices):
    """What the stock of a product says about buying more of it."""

    IN_STOCK = "in-stock", "In stock"
    ON_ORDER = "on-order", "On order"
    REORDER = "reorder", "Reorder"
    DISCONTINUED = "discontinued", "Discontinued"


class PurchaseStatus(models.TextChoices):
    """How far a purchase has come."""

    OPEN = "open", "On its way"
    OVERDUE = "overdue", "Overdue"
    RECEIVED = "received", "Received"
    CANCELLED = "cancelled", "Cancelled"


class MovementReason(models.TextChoices):
    """Why the units in stock changed."""

    SOLD = "sold", "Sold"
    CANCELLED = "cancelled", "Order cancelled"
    RECEIVED = "received", "Received"
    COUNTED = "counted", "Stock count"


class Purchase(models.Model):
    """Products ordered from one supplier."""

    supplier = models.ForeignKey(Supplier, on_delete=models.PROTECT, related_name="purchases")
    origin = models.CharField(max_length=10, choices=Origin)
    placed_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, related_name="purchases"
    )
    ordered_on = models.DateField()
    expected_on = models.DateField()
    closed_on = models.DateField(null=True)
    is_cancelled = models.BooleanField(default=False)

    class Meta:
        db_table = "purchases"

    def __str__(self) -> str:
        return f"Purchase {self.pk}"

    def get_absolute_url(self) -> str:
        return reverse("purchase", args=[self.pk])

    @property
    def status(self) -> PurchaseStatus:
        """Cancelled means that the rest was cancelled. Some of the units may have come in before."""
        if self.is_cancelled:
            return PurchaseStatus.CANCELLED
        if self.closed_on:
            return PurchaseStatus.RECEIVED
        is_overdue = self.expected_on < timezone.localdate()
        return PurchaseStatus.OVERDUE if is_overdue else PurchaseStatus.OPEN


class PurchaseLine(models.Model):
    """One product of a purchase, with the units ordered and the units that came in so far."""

    purchase = models.ForeignKey(Purchase, on_delete=models.CASCADE, related_name="lines")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="purchase_lines")
    quantity = models.PositiveSmallIntegerField()
    received = models.PositiveSmallIntegerField(default=0)

    class Meta:
        db_table = "purchase_lines"
        constraints = [
            models.UniqueConstraint(
                fields=["purchase", "product"], name="unique_product_in_purchase"
            ),
            models.CheckConstraint(
                condition=Q(received__lte=F("quantity")), name="received_no_more_than_ordered"
            ),
        ]

    def __str__(self) -> str:
        return f"{self.purchase} - {self.product}"

    @property
    def outstanding(self) -> int:
        """Units that still have to come in. The rest of a cancelled purchase never does."""
        return 0 if self.purchase.closed_on else self.quantity - self.received


class StockMovement(models.Model):
    """One change of the units in stock, negative when units leave."""

    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name="movements")
    moved_on = models.DateField()
    quantity = models.IntegerField()
    reason = models.CharField(max_length=10, choices=MovementReason)
    # A cancelled order is removed, but the ledger still has to tell its number
    order = models.ForeignKey(
        Order,
        on_delete=models.DO_NOTHING,
        db_constraint=False,
        null=True,
        related_name="movements",
    )
    purchase = models.ForeignKey(
        Purchase, on_delete=models.CASCADE, null=True, related_name="movements"
    )
    moved_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, related_name="stock_movements"
    )
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        db_table = "stock_movements"

    def __str__(self) -> str:
        return f"{self.product}: {self.quantity:+}"
