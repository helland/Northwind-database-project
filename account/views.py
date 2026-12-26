"""Views for the account application."""

from __future__ import annotations

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from main.models import Product, ProductList

from . import services
from .forms import (
    AddProductForm,
    AddToListForm,
    NewListForm,
    QuantitiesForm,
    RenameListForm,
)


@login_required
def my_product_lists(request: HttpRequest) -> HttpResponse:
    """All product lists of the current user, and a form that starts a new one."""
    form = NewListForm(request.POST or None)
    if request.method == "POST" and form.is_valid():
        return redirect(
            "product-list-details", services.create_list(request.user, form.cleaned_data["name"]).pk
        )
    return render(request, "account/product_lists.html", {
        "form": form,
        "product_lists": services.get_lists(request.user),
    })


@login_required
def view_product_list(request: HttpRequest, product_list_id: int) -> HttpResponse:
    """One list with its products."""
    product_list = _own_list(request, product_list_id)
    entries = services.get_entries(product_list)
    # The table is one form, so the button that removes a product saves the quantities as well
    if request.method == "POST" and request.POST.get("remove", "").isdecimal():
        entries.filter(product=request.POST["remove"]).delete()
        entries = services.get_entries(product_list)
    quantities = QuantitiesForm(entries, request.POST or None)
    if request.method == "POST" and quantities.is_valid():
        services.set_quantities(quantities.entries, quantities.quantities())
        messages.success(request, "The list is saved.")
        return redirect("product-list-details", product_list.pk)
    return _show_list(request, product_list, quantities=quantities)


@login_required
@require_POST
def add_product(request: HttpRequest, product_list_id: int) -> HttpResponse:
    """Add a product from the page of the list."""
    product_list = _own_list(request, product_list_id)
    form = AddProductForm(request.POST)
    if not form.is_valid():
        return _show_list(request, product_list, add_form=form)
    services.add_product(product_list, **form.cleaned_data)
    messages.success(request, f"{form.cleaned_data['product']} is in the list.")
    return redirect("product-list-details", product_list.pk)


@login_required
@require_POST
def add_to_list(request: HttpRequest, product_id: int) -> HttpResponse:
    """Add a product from its own page, to the chosen list or to a new one."""
    product = get_object_or_404(Product, pk=product_id)
    form = AddToListForm(request.user, request.POST)
    if not form.is_valid():
        messages.error(
            request, f"Choose one of your lists and a quantity from 1 to {services.MAX_QUANTITY:,}."
        )
        return redirect(product)
    product_list = form.cleaned_data["product_list"] or services.create_list(request.user)
    services.add_product(product_list, product, form.cleaned_data["quantity"])
    messages.success(request, f"{product} is in the list {product_list.name}.")
    return redirect(product)


@login_required
@require_POST
def rename_product_list(request: HttpRequest, product_list_id: int) -> HttpResponse:
    product_list = _own_list(request, product_list_id)
    form = RenameListForm(request.POST, instance=product_list)
    if not form.is_valid():
        product_list.refresh_from_db()
        return _show_list(request, product_list, rename_form=form)
    form.save()
    messages.success(request, "The list has a new name.")
    return redirect("product-list-details", product_list.pk)


@login_required
@require_POST
def delete_product_list(request: HttpRequest, product_list_id: int) -> HttpResponse:
    product_list = _own_list(request, product_list_id)
    product_list.delete()
    messages.success(request, f"The list {product_list.name} is deleted.")
    return redirect("product-lists")


def _own_list(request: HttpRequest, product_list_id: int) -> ProductList:
    """A list of the current user. Someone else's list doesn't exist as far as they can tell."""
    return get_object_or_404(ProductList, pk=product_list_id, user=request.user)


def _show_list(
    request: HttpRequest,
    product_list: ProductList,
    *,
    quantities: QuantitiesForm | None = None,
    add_form: AddProductForm | None = None,
    rename_form: RenameListForm | None = None,
) -> HttpResponse:
    """The page of a list. A form that was sent with a mistake is shown again as it was."""
    quantities = quantities or QuantitiesForm(services.get_entries(product_list))
    return render(request, "account/product_list_detail.html", {
        "product_list": product_list,
        "quantities": quantities,
        "total": sum(entry.line_total for entry in quantities.entries),
        "add_form": add_form or AddProductForm(),
        "rename_form": rename_form or RenameListForm(instance=product_list),
    })
