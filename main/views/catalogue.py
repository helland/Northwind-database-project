"""Products, suppliers, categories and shippers. These pages are public."""

from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, render

from account.forms import AddToListForm
from stock.services import inventory, purchases

from ..figures import sales_figures
from ..roles import SEE_OFFICE
from ..services import catalogue, sales
from ..services.orders import get_order_lines

RECENT_ORDER_LINES = 10


def products_view(request: HttpRequest) -> HttpResponse:
    return render(request, "main/products_view.html", {
        "products": catalogue.get_all_products(),
    })


def product_view(request: HttpRequest, product_id: int) -> HttpResponse:
    """One product. The office also sees its sales, and customers can order it."""
    product = get_object_or_404(catalogue.get_all_products(), pk=product_id)
    context = {"product": product}
    if hasattr(request.user, "customer_access"):
        context["can_order"] = catalogue.get_products_for_sale().contains(product)
    if request.user.is_authenticated:
        context["list_form"] = AddToListForm(request.user)
    if request.user.has_perm(SEE_OFFICE):
        context |= {
            "level": inventory.get_level(product),
            "incoming": purchases.get_incoming(product),
            "figures": sales_figures(sales.totals_for(product=product), units=True),
            "recent_lines": get_order_lines().filter(product=product)[:RECENT_ORDER_LINES],
        }
    return render(request, "main/product_view.html", context)


def suppliers_view(request: HttpRequest) -> HttpResponse:
    return render(request, "main/suppliers_view.html", {
        "suppliers": catalogue.get_all_suppliers(),
    })


def supplier_view(request: HttpRequest, supplier_id: int) -> HttpResponse:
    """One supplier with its products. The office also sees its sales and purchases."""
    supplier = get_object_or_404(catalogue.get_all_suppliers(), pk=supplier_id)
    context = {
        "supplier": supplier,
        "products": catalogue.get_all_products().filter(supplier=supplier),
    }
    if request.user.has_perm(SEE_OFFICE):
        context |= {
            "figures": sales_figures(sales.totals_for(product__supplier=supplier), units=True),
            "purchases": purchases.get_all_purchases().filter(supplier=supplier),
        }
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
