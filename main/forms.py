"""Forms for the Northwind main application."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, timedelta
from decimal import Decimal
from typing import Any

from django import forms
from django.contrib.admin.forms import AdminAuthenticationForm
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.contrib.auth.models import User
from django.utils import timezone

from stock.services.ledger import MAX_UNITS, NotEnoughStock

from . import formats
from .models import Category, Customer, Employee, Product, Shipper
from .services.catalogue import get_products_for_sale
from .services.orders import NewLine
from .services.people import get_customer_countries
from .services.sales import DiscountGroup, SalesFilter
from .sign_in_limit import SignInLimitMixin

# Northwind's own orders ask for delivery within four weeks
USUAL_DELIVERY_TIME = timedelta(weeks=4)

DISCOUNTS = [("0", "None"), *((f"0.{percent:02}", f"{percent}%") for percent in (5, 10, 15, 20, 25))]


class DateInput(forms.DateInput):
    """The browser's own date picker, which only understands dates written as 1997-12-31."""

    input_type = "date"

    def __init__(self) -> None:
        super().__init__(format="%Y-%m-%d")


class RegisterForm(UserCreationForm):
    """User registration with required email field."""

    email = forms.EmailField(required=True)

    class Meta:
        model = User
        fields = ["username", "email", "password1", "password2"]


class SignInForm(SignInLimitMixin, AuthenticationForm):
    """Username and password for the site."""


class AdminSignInForm(SignInLimitMixin, AdminAuthenticationForm):
    """Username and password for the admin."""


class ReportFilterForm(forms.Form):
    """Narrows a statistics page down. Each page names the fields it uses."""

    start = forms.DateField(label="From", required=False, widget=DateInput)
    end = forms.DateField(label="To", required=False, widget=DateInput)
    country = forms.ChoiceField(required=False)
    category = forms.ModelChoiceField(
        queryset=Category.objects.order_by("category_name"),
        required=False,
        empty_label="All categories",
    )
    group = forms.ChoiceField(label="Split by", choices=DiscountGroup.choices, required=False)

    def __init__(self, data: Any, *, uses: Iterable[str]) -> None:
        super().__init__(data)
        for name in set(self.fields) - set(uses):
            del self.fields[name]
        if "country" in self.fields:
            countries = [(country, country) for country in get_customer_countries()]
            self.fields["country"].choices = [("", "All countries"), *countries]

    def clean(self) -> dict[str, Any]:
        cleaned_data = super().clean()
        start, end = cleaned_data.get("start"), cleaned_data.get("end")
        if start and end and end < start:
            self.add_error("end", "The period ends before it starts.")
        return cleaned_data

    def sales_filter(self) -> SalesFilter:
        category = self.cleaned_data.get("category")
        return SalesFilter(
            start=self.cleaned_data.get("start"),
            end=self.cleaned_data.get("end"),
            country=self.cleaned_data.get("country", ""),
            category_id=category.pk if category else None,
        )


def _usual_required_date() -> date:
    return timezone.localdate() + USUAL_DELIVERY_TIME


class RequiredByForm(forms.Form):
    """When the customer needs the products."""

    required_date = forms.DateField(
        label="Required by", widget=DateInput, initial=_usual_required_date
    )

    def clean_required_date(self) -> date:
        required_date = self.cleaned_data["required_date"]
        if required_date < timezone.localdate():
            raise forms.ValidationError("This date has already passed.")
        return required_date


class OrderForm(RequiredByForm):
    """Who a new order is for and how it is delivered."""

    customer = forms.ModelChoiceField(
        queryset=Customer.objects.order_by("company_name"), empty_label="Choose a customer"
    )
    employee = forms.ModelChoiceField(
        queryset=Employee.objects.order_by("last_name"), empty_label="Choose an employee"
    )
    shipper = forms.ModelChoiceField(
        queryset=Shipper.objects.order_by("company_name"), empty_label="Choose a shipper"
    )
    freight = forms.DecimalField(min_value=0, max_digits=7, decimal_places=2, initial=0)


class ProductLineForm(forms.Form):
    """One product on a new order. ``products`` has everything that is for sale, by id as text."""

    product = forms.TypedChoiceField(empty_value=None)
    quantity = forms.IntegerField(min_value=1, max_value=MAX_UNITS)

    def __init__(self, *args: Any, products: dict[str, Product], **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.fields["product"].choices = [
            ("", "Choose a product"),
            *((product_id, self._describe(product)) for product_id, product in products.items()),
        ]
        self.fields["product"].coerce = products.get

    @staticmethod
    def _describe(product: Product) -> str:
        price = formats.money(product.unit_price)
        return f"{product.product_name}, {price}, {product.units_in_stock or 0} in stock"


class OrderLineForm(ProductLineForm):
    """One product on an order that the office places."""

    discount = forms.TypedChoiceField(choices=DISCOUNTS, coerce=Decimal, initial="0")


class BaseOrderLineFormSet(forms.BaseFormSet):
    """The products on a new order. Rows that are left empty don't count."""

    def __init__(self, data: Any = None, *, start_with: Iterable[dict[str, Any]] = ()) -> None:
        """``start_with`` has the values of the first rows."""
        products = {str(product.pk): product for product in get_products_for_sale()}
        rows = list(start_with)
        super().__init__(data, prefix="lines", initial=rows, form_kwargs={"products": products})
        self.extra += len(rows)

    def initial_form_count(self) -> int:
        """Rows with values count as new ones too, because those may be cleared."""
        return 0

    def clean(self) -> None:
        if any(self.errors):
            return
        products = set()
        for form in self._filled_in():
            product = form.cleaned_data["product"]
            if product in products:
                form.add_error("product", "This product is already on the order.")
            products.add(product)
        if not products:
            raise forms.ValidationError("Choose at least one product.")

    def _filled_in(self) -> list[OrderLineForm]:
        return [form for form in self.forms if form.cleaned_data]

    def lines(self) -> list[NewLine]:
        return [
            NewLine(
                product_id=form.cleaned_data["product"].pk,
                quantity=form.cleaned_data["quantity"],
                discount=form.cleaned_data.get("discount", Decimal(0)),
            )
            for form in self._filled_in()
        ]

    def show_stock_errors(self, shortage: NotEnoughStock) -> None:
        """Tell on each row what is left of its product."""
        for form in self._filled_in():
            in_stock = shortage.in_stock.get(form.cleaned_data["product"].pk)
            if in_stock is not None:
                form.add_error("quantity", f"Only {in_stock} in stock.")


OrderLineFormSet = forms.formset_factory(
    OrderLineForm, formset=BaseOrderLineFormSet, extra=3, max_num=50, validate_max=True
)
