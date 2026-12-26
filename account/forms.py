"""Forms for the product lists."""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from typing import Any

from django import forms
from django.contrib.auth.models import User
from django.forms.boundfield import BoundField

from main.models import Product, ProductList, ProductListEntry

from .services import MAX_QUANTITY


class NewListForm(forms.Form):
    """Starts a list."""

    name = forms.CharField(
        max_length=255,
        required=False,
        label="Name of a new list",
        help_text="Leave it empty to use today's date.",
    )


class RenameListForm(forms.ModelForm):
    """Gives a list another name."""

    class Meta:
        model = ProductList
        fields = ["name"]


class AddProductForm(forms.Form):
    """Puts a product in a list, from the page of the list."""

    product = forms.ModelChoiceField(
        queryset=Product.objects.order_by("product_name"), empty_label="Choose a product"
    )
    quantity = forms.IntegerField(min_value=1, max_value=MAX_QUANTITY, initial=1)


class AddToListForm(forms.Form):
    """Puts a product in one of the user's lists, from the page of the product."""

    product_list = forms.ModelChoiceField(
        queryset=ProductList.objects.none(),
        required=False,
        label="List",
        empty_label="A new list",
    )
    quantity = forms.IntegerField(min_value=1, max_value=MAX_QUANTITY, initial=1)

    def __init__(self, user: User, data: Any = None) -> None:
        super().__init__(data)
        self.fields["product_list"].queryset = ProductList.objects.filter(user=user)
        self.fields["product_list"].label_from_instance = lambda product_list: product_list.name


class QuantitiesForm(forms.Form):
    """One quantity field for every product in a list."""

    def __init__(self, entries: Iterable[ProductListEntry], data: Any = None) -> None:
        super().__init__(data)
        self.entries = list(entries)
        for entry in self.entries:
            name = self._field_name(entry)
            self.fields[name] = forms.IntegerField(
                min_value=1,
                max_value=MAX_QUANTITY,
                initial=entry.quantity,
                label=f"Quantity of {entry.product.product_name}",
                # Someone who has the list open in two tabs can send it without a product that
                # was added in the other one. A disabled field keeps its initial value.
                disabled=data is not None and name not in data,
            )

    @staticmethod
    def _field_name(entry: ProductListEntry) -> str:
        return f"quantity-{entry.product_id}"

    def rows(self) -> Iterator[tuple[ProductListEntry, BoundField]]:
        """Each entry with its field."""
        for entry in self.entries:
            yield entry, self[self._field_name(entry)]

    def quantities(self) -> dict[int, int]:
        """The quantities by product id."""
        return {
            entry.product_id: self.cleaned_data[self._field_name(entry)] for entry in self.entries
        }
