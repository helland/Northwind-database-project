"""Views for the account application."""

from __future__ import annotations

from django.contrib.auth.decorators import login_required
from django.shortcuts import get_object_or_404, render

from main.models import ProductList

LOGIN_URL = "/login/"


@login_required(login_url=LOGIN_URL)
def my_product_lists(request):
    """Show all product lists owned by the current user."""
    product_lists = ProductList.objects.filter(user=request.user)
    return render(request, "account/product_lists.html", {
        "product_lists": product_lists,
    })


@login_required(login_url=LOGIN_URL)
def view_product_list(request, product_list_id: int):
    """Show products inside a single list."""
    product_list = get_object_or_404(
        ProductList, product_list_id=product_list_id, user=request.user
    )
    entries = product_list.entries.select_related("product__supplier", "product__category")

    products = [
        {
            "product_id": e.product.product_id,
            "product_name": e.product.product_name,
            "unit_price": e.product.unit_price,
            "units_in_stock": e.product.units_in_stock,
            "supplier_name": e.product.supplier.company_name if e.product.supplier else "-",
            "category_name": e.product.category.category_name if e.product.category else "-",
        }
        for e in entries
    ]

    return render(request, "account/product_list_detail.html", {
        "product_list": product_list,
        "products": products,
    })
