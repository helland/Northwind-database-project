"""Forms for the customer portal, for customers and for the office."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from django import forms
from django.forms.boundfield import BoundField
from django.utils import timezone

from main import formats
from main.forms import (
    DISCOUNTS,
    BaseOrderLineFormSet,
    DateInput,
    ProductLineForm,
    RequiredByForm,
)
from main.models import Shipper
from main.services.freight import get_freight_rates

from .models import Quote, QuoteLine

LONGEST_MESSAGE = 1_000

USUAL_VALIDITY = timedelta(weeks=2)

LineFormSet = forms.formset_factory(
    ProductLineForm, formset=BaseOrderLineFormSet, extra=3, max_num=50, validate_max=True
)


class MessageField(forms.CharField):
    """A few lines of text."""

    def __init__(self, **options: Any) -> None:
        super().__init__(
            max_length=LONGEST_MESSAGE, widget=forms.Textarea(attrs={"rows": 4}), **options
        )


class ShipperField(forms.ModelChoiceField):
    """The shippers with what each of them usually charges."""

    def __init__(self) -> None:
        super().__init__(queryset=Shipper.objects.order_by("company_name"), empty_label=None)
        self.rates: dict[int, Decimal] = {}

    def label_from_instance(self, shipper: Shipper) -> str:
        return f"{shipper.company_name}, about {formats.money(self.rates[shipper.pk])} per unit"


class DeliveryForm(RequiredByForm):
    """How and when an order has to come."""

    shipper = ShipperField()

    def __init__(self, data: Any = None, *, usual_shipper: Shipper | None = None) -> None:
        super().__init__(data, initial={"shipper": usual_shipper})
        self.fields["shipper"].rates = get_freight_rates()


class QuestionForm(forms.Form):
    """What the customer wants to say with the products of a new quote."""

    message = MessageField(
        required=False,
        label="Message",
        help_text="For example, when you need the products or what you pay elsewhere.",
    )


class AcceptForm(RequiredByForm):
    """The customer agrees to the amount on the page."""

    to_pay = forms.DecimalField(widget=forms.HiddenInput)


def _usual_last_day() -> date:
    return timezone.localdate() + USUAL_VALIDITY


class OfferForm(forms.Form):
    """Northwind's offer: a discount for each product, the freight and how long it stands."""

    shipper = ShipperField()
    freight = forms.DecimalField(min_value=0, max_digits=7, decimal_places=2)
    valid_until = forms.DateField(label="Valid until", widget=DateInput, initial=_usual_last_day)
    answer = MessageField(required=False, label="Message to the customer")

    def __init__(self, quote: Quote, data: Any = None, *, initial: dict[str, Any]) -> None:
        super().__init__(data, initial=initial)
        self.fields["shipper"].rates = get_freight_rates()
        self.lines = list(quote.lines.all())
        for line in self.lines:
            self.fields[self._field_name(line)] = forms.TypedChoiceField(
                label=f"Discount on {line.product}",
                choices=DISCOUNTS,
                coerce=Decimal,
                initial=line.discount or "0",
            )

    @staticmethod
    def _field_name(line: QuoteLine) -> str:
        return f"discount-{line.product_id}"

    def clean_valid_until(self) -> date:
        valid_until = self.cleaned_data["valid_until"]
        if valid_until < timezone.localdate():
            raise forms.ValidationError("This date has already passed.")
        return valid_until

    def rows(self) -> Iterator[tuple[QuoteLine, BoundField]]:
        """Each product with the field for its discount."""
        for line in self.lines:
            yield line, self[self._field_name(line)]

    def offer(self) -> dict[str, Any]:
        """What was filled in, with the discounts by product id."""
        values = {
            name: self.cleaned_data[name] for name in ("shipper", "freight", "valid_until", "answer")
        }
        discounts = {
            line.product_id: self.cleaned_data[self._field_name(line)] for line in self.lines
        }
        return values | {"discounts": discounts}


class RefuseForm(forms.Form):
    """Why Northwind makes no offer."""

    reason = MessageField(label="Reason")
