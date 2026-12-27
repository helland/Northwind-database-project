"""Who may see the orders of a customer, and the quotes that customers ask for."""

from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

from django.contrib.auth.models import User
from django.db import models
from django.urls import reverse
from django.utils import timezone

from main.fields import to_cents
from main.models import Customer, Order, Product, Shipper

# An invitation that nobody used by then doesn't work anymore
INVITATION_LASTS = timedelta(days=7)


class QuoteStatus(models.TextChoices):
    """How far a quote has come."""

    REQUESTED = "requested", "Requested"
    OFFERED = "offered", "Offered"
    EXPIRED = "expired", "Expired"
    ACCEPTED = "accepted", "Accepted"
    DECLINED = "declined", "Declined"
    REFUSED = "refused", "No offer"


class CustomerAccess(models.Model):
    """Lets an account see the orders of a customer. Without an account it is an invitation."""

    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="access")
    user = models.OneToOneField(
        User, on_delete=models.CASCADE, null=True, related_name="customer_access"
    )
    invited_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, related_name="invitations"
    )
    invited_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "customer_access"
        verbose_name_plural = "customer access"

    def __str__(self) -> str:
        return f"{self.user or 'Invitation'}, {self.customer}"

    @property
    def expires_at(self) -> datetime:
        """When the link of the invitation stops working."""
        return self.invited_at + INVITATION_LASTS

    @property
    def is_expired(self) -> bool:
        """Whether the link is too old. Access that someone has doesn't end."""
        return self.expires_at <= timezone.now()


class Quote(models.Model):
    """Products that a customer wants a price for, and what Northwind offers."""

    customer = models.ForeignKey(Customer, on_delete=models.CASCADE, related_name="quotes")
    status = models.CharField(
        max_length=10, choices=QuoteStatus, default=QuoteStatus.REQUESTED
    )
    requested_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, related_name="requested_quotes"
    )
    requested_at = models.DateTimeField(auto_now_add=True)
    message = models.TextField(blank=True)
    answered_by = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, related_name="answered_quotes"
    )
    answer = models.TextField(blank=True)
    shipper = models.ForeignKey(Shipper, on_delete=models.PROTECT, null=True, related_name="quotes")
    freight = models.DecimalField(max_digits=7, decimal_places=2, null=True)
    valid_until = models.DateField(null=True)
    # An order that is cancelled is removed, but the quote still has to tell its number
    order = models.OneToOneField(
        Order, on_delete=models.DO_NOTHING, db_constraint=False, null=True, related_name="quote"
    )

    class Meta:
        db_table = "quotes"

    def __str__(self) -> str:
        return f"Quote {self.pk}"

    def get_absolute_url(self) -> str:
        return reverse("quote", args=[self.pk])

    @property
    def current_status(self) -> QuoteStatus:
        """The status today. Nothing happens in the database when an offer expires."""
        if self.status == QuoteStatus.OFFERED and self.valid_until < timezone.localdate():
            return QuoteStatus.EXPIRED
        return QuoteStatus(self.status)

    @property
    def has_offer(self) -> bool:
        """Whether there are offered prices to show."""
        return self.valid_until is not None and self.status != QuoteStatus.REFUSED

    @property
    def is_decided(self) -> bool:
        """Whether the customer said yes or no. Until then Northwind can change its answer."""
        return self.status in (QuoteStatus.ACCEPTED, QuoteStatus.DECLINED)

    @property
    def units(self) -> int:
        return sum(line.quantity for line in self.lines.all())

    @property
    def value(self) -> Decimal:
        """What the products come to, at the offered prices or else at today's."""
        return sum((line.line_total for line in self.lines.all()), Decimal(0))

    @property
    def to_pay(self) -> Decimal:
        return self.value + (self.freight or 0)


class QuoteLine(models.Model):
    """One product of a quote. Its price is empty until Northwind makes an offer."""

    quote = models.ForeignKey(Quote, on_delete=models.CASCADE, related_name="lines")
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name="quote_lines")
    quantity = models.PositiveSmallIntegerField()
    offered_price = models.DecimalField(max_digits=10, decimal_places=2, null=True)
    discount = models.DecimalField(max_digits=3, decimal_places=2, default=0)

    class Meta:
        db_table = "quote_lines"
        constraints = [
            models.UniqueConstraint(fields=["quote", "product"], name="unique_product_in_quote")
        ]

    def __str__(self) -> str:
        return f"{self.quote} - {self.product}"

    @property
    def unit_price(self) -> Decimal:
        """The offered price, or today's while there is no offer."""
        if self.offered_price is None:
            return self.product.unit_price or Decimal(0)
        return self.offered_price

    @property
    def discount_percent(self) -> Decimal:
        return self.discount * 100

    @property
    def line_total(self) -> Decimal:
        """The amount after discount, in whole cents like on the invoice."""
        return to_cents(self.unit_price * self.quantity * (1 - self.discount))
