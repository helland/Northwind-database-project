"""Products, suppliers, categories and shippers. These pages are public."""

from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, render

from account.forms import AddToListForm

from ..figures import sales_figures
from ..services import catalogue, sales
from ..services.orders import get_order_lines

RECENT_ORDER_LINES = 10


def products_view(request: HttpRequest) -> HttpResponse:
    return render(request, "main/products_view.html", {
        "products": catalogue.get_all_products(),
    })


def product_view(request: HttpRequest, product_id: int) -> HttpResponse:
    """One product. Members also see its sales and can put it in a list."""
    product = get_object_or_404(catalogue.get_all_products(), pk=product_id)
    context = {"product": product}
    if request.user.is_authenticated:
        context |= {
            "figures": sales_figures(sales.totals_for(product=product), units=True),
            "recent_lines": get_order_lines().filter(product=product)[:RECENT_ORDER_LINES],
            "list_form": AddToListForm(request.user),
        }
    return render(request, "main/product_view.html", context)


def suppliers_view(request: HttpRequest) -> HttpResponse:
    return render(request, "main/suppliers_view.html", {
        "suppliers": catalogue.get_all_suppliers(),
    })


def supplier_view(request: HttpRequest, supplier_id: int) -> HttpResponse:
    """One supplier with its products. Members also see what those products brought in."""
    supplier = get_object_or_404(catalogue.get_all_suppliers(), pk=supplier_id)
    context = {
        "supplier": supplier,
        "products": catalogue.get_all_products().filter(supplier=supplier),
    }
    if request.user.is_authenticated:
        context["figures"] = sales_figures(
            sales.totals_for(product__supplier=supplier), units=True
        )
    return render(request, "main/supplier_view.html", context)


def categories_view(request: HttpRequest) -> HttpResponse:
    return render(request, "main/categories_view.html", {
        "categories": catalogue.get_all_categories(),
    })


def category_view(request: HttpRequest, category_id: int) -> HttpResponse:
    """One category with its products."""
    category = get_object_or_404(catalogue.get_all_categories(), pk=category_id)
    return render(request, "main/category_view.html", {
        "category": category,
        "products": catalogue.get_all_products().filter(category=category),
    })


def shippers_view(request: HttpRequest) -> HttpResponse:
    return render(request, "main/shippers_view.html", {
        "shippers": catalogue.get_all_shippers(),
    })
