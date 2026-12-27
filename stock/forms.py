"""Forms for buying products, receiving them and counting the stock."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from datetime import date
from typing import Any

from django import forms
from django.forms.boundfield import BoundField
from django.utils import timezone

from main.forms import DateInput
from main.models import Product

from .models import PurchaseLine
from .services.inventory import StockLevel
from .services.ledger import MAX_UNITS
from .services.purchases import USUAL_DELIVERY_TIME


class UnitsForm(forms.Form):
    """One field per product for its units. A product that stays empty doesn't count."""

    nothing_filled_in: str

    def __init__(self, data: Any = None) -> None:
        super().__init__(data)
        self.products: dict[str, Product] = {}

    def add_product(self, product: Product, *, initial: int | None, max_value: int) -> None:
        name = self._field_name(product)
        self.products[name] = product
        self.fields[name] = forms.IntegerField(
            label=f"Units of {product}",
            required=False,
            min_value=0,
            max_value=max_value,
            initial=initial,
        )

    @staticmethod
    def _field_name(product: Product) -> str:
        return f"units-{product.pk}"

    def field_for(self, product: Product) -> BoundField | None:
        """The field of a product, or nothing when it has none."""
        name = self._field_name(product)
        return self[name] if name in self.fields else None

    def clean(self) -> dict[str, Any]:
        cleaned_data = super().clean()
        if self.products and not self.errors and not self.units():
            raise forms.ValidationError(self.nothing_filled_in)
        return cleaned_data

    def units(self) -> dict[int, int]:
        """The units by product id."""
        return {
            product.pk: self.cleaned_data[name]
            for name, product in self.products.items()
            if self.cleaned_data[name]
        }


def _usual_delivery_date() -> date:
    return timezone.localdate() + USUAL_DELIVERY_TIME


class PurchaseForm(UnitsForm):
    """What to buy from a supplier, filled in with what is running low."""

    expected_on = forms.DateField(
        label="Expected on", widget=DateInput, initial=_usual_delivery_date
    )
    nothing_filled_in = "Fill in how many units to buy."

    def __init__(self, levels: Iterable[StockLevel], data: Any = None) -> None:
        super().__init__(data)
        self.levels = list(levels)
        for level in self.levels:
            self.add_product(
                level.product,
                initial=level.to_buy or None,
                max_value=MAX_UNITS - level.on_order,
            )

    def clean_expected_on(self) -> date:
        expected_on = self.cleaned_data["expected_on"]
        if expected_on < timezone.localdate():
            raise forms.ValidationError("This date has already passed.")
        return expected_on

    def rows(self) -> Iterator[tuple[StockLevel, BoundField]]:
        """Each product with its field."""
        for level in self.levels:
            yield level, self.field_for(level.product)


class ReceiveForm(UnitsForm):
    """What came in of a purchase, filled in with everything that is still to come."""

    nothing_filled_in = "Fill in how many units came in."

    def __init__(self, lines: Iterable[PurchaseLine], data: Any = None) -> None:
        super().__init__(data)
        self.lines = list(lines)
        for line in self.lines:
            if line.outstanding:
                self.add_product(
                    line.product, initial=line.outstanding, max_value=line.outstanding
                )

    def rows(self) -> Iterator[tuple[PurchaseLine, BoundField | None]]:
        """Each line with its field, or without one when nothing is to come."""
        for line in self.lines:
            yield line, self.field_for(line.product)


class StockCountForm(forms.Form):
    """How many units of a product there really are."""

    units = forms.IntegerField(
        label="Units counted",
        min_value=0,
        max_value=MAX_UNITS,
        help_text="Leave out the units that wait to be shipped with an open order.",
    )
    note = forms.CharField(
        max_length=200, required=False, help_text="For example, what was broken or found."
    )
