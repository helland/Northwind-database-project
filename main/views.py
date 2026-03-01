"""
Views for the Northwind main application.

Each view is kept thin — complex queries live in ``services.py``.
"""

from __future__ import annotations

from django.contrib import messages
from django.contrib.auth import authenticate
from django.contrib.auth import login as auth_login
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils import timezone

from . import services
from .forms import LoginForm, ProductSelectionForm, RegisterForm
from .models import Product, ProductList, ProductListEntry

LOGIN_URL = "/login/"


# ---------------------------------------------------------------------------
# Public pages
# ---------------------------------------------------------------------------


def home(request):
    return render(request, "main/home.html")


def products_view(request):
    return render(request, "main/products_view.html", {
        "products": services.get_all_products(),
    })


def suppliers_view(request):
    return render(request, "main/suppliers_view.html", {
        "suppliers": services.get_all_suppliers(),
    })


def categories_view(request):
    return render(request, "main/categories_view.html", {
        "categories": services.get_all_categories(),
    })


def shippers_view(request):
    return render(request, "main/shippers_view.html", {
        "shippers": services.get_all_shippers(),
    })


# ---------------------------------------------------------------------------
# Authenticated data pages
# ---------------------------------------------------------------------------


@login_required(login_url=LOGIN_URL)
def orders_view(request):
    return render(request, "main/orders_view.html", {
        "order_details": services.get_order_lines(),
    })


@login_required(login_url=LOGIN_URL)
def customers_view(request):
    return render(request, "main/customers_view.html", {
        "customers": services.get_all_customers(),
    })


@login_required(login_url=LOGIN_URL)
def employees_view(request):
    return render(request, "main/employees_view.html", {
        "employees": services.get_all_employees(),
    })


@login_required(login_url=LOGIN_URL)
def demographics_view(request):
    from .models import CustomerDemographic
    demographics = CustomerDemographic.objects.all()
    return render(request, "main/customer_demographics_view.html", {
        "demographics": demographics,
    })


# ---------------------------------------------------------------------------
# Statistics / analytics views
# ---------------------------------------------------------------------------


@login_required(login_url=LOGIN_URL)
def statistics_dashboard(request):
    """Overview dashboard linking to each statistics page."""
    return render(request, "main/statistics/dashboard.html")


@login_required(login_url=LOGIN_URL)
def employee_sales_view(request):
    return render(request, "main/statistics/employee_sales.html", {
        "stats": services.employee_sales_stats(),
    })


@login_required(login_url=LOGIN_URL)
def sales_by_category_view(request):
    return render(request, "main/statistics/sales_by_category.html", {
        "stats": services.sales_by_category(),
    })


@login_required(login_url=LOGIN_URL)
def vendor_revenue_view(request):
    return render(request, "main/statistics/vendor_revenue.html", {
        "stats": services.vendor_revenue(),
    })


@login_required(login_url=LOGIN_URL)
def monthly_sales_view(request):
    return render(request, "main/statistics/monthly_sales.html", {
        "stats": services.monthly_sales(),
    })


@login_required(login_url=LOGIN_URL)
def avg_order_value_view(request):
    return render(request, "main/statistics/avg_order_value.html", {
        "stats": services.avg_order_value_per_customer(),
    })


@login_required(login_url=LOGIN_URL)
def delivery_times_view(request):
    return render(request, "main/statistics/delivery_times.html", {
        "stats": services.delivery_times_per_shipper(),
    })


@login_required(login_url=LOGIN_URL)
def top_products_view(request):
    return render(request, "main/statistics/top_products.html", {
        "stats": services.top_products(),
    })


@login_required(login_url=LOGIN_URL)
def inventory_view(request):
    return render(request, "main/statistics/inventory.html", {
        "stats": services.inventory_summary(),
    })


# ---------------------------------------------------------------------------
# Product list management
# ---------------------------------------------------------------------------


@login_required(login_url=LOGIN_URL)
def create_product_list(request):
    """Add products to a session-stored list, then save."""
    list_name = request.session.get("list_name", "")

    if request.method == "POST":
        form = ProductSelectionForm(request.POST)
        if form.is_valid():
            product = form.cleaned_data["product"]
            list_name = form.cleaned_data.get("list_name", "")

            selected = request.session.setdefault("selected_products", [])
            selected.append(product.product_id)
            request.session.modified = True
            request.session["list_name"] = list_name

            if request.POST.get("action") == "save":
                return redirect("save-product-list")
            return redirect("create-product-list")
    else:
        form = ProductSelectionForm()

    selected_ids = request.session.get("selected_products", [])
    selected_products = Product.objects.filter(product_id__in=selected_ids).select_related(
        "supplier", "category"
    )

    return render(request, "main/product_selection.html", {
        "form": form,
        "selected_products": selected_products,
        "list_name": list_name,
    })


@login_required(login_url=LOGIN_URL)
def save_product_list(request):
    """Persist the session product list to the database."""
    list_name = request.session.get("list_name", "")
    selected_ids = request.session.get("selected_products", [])
    now = timezone.now()

    if not list_name:
        list_name = f"product-list-{now:%Y-%m-%d-%H%M}"

    if selected_ids:
        product_list = ProductList.objects.create(
            user=request.user, name=list_name, created_at=now
        )
        for pid in selected_ids:
            product = Product.objects.get(product_id=pid)
            ProductListEntry.objects.create(product_list=product_list, product=product)

        request.session.pop("selected_products", None)
        request.session.pop("list_name", None)
        messages.success(request, "Product list created successfully!")

    return redirect("create-product-list")


# ---------------------------------------------------------------------------
# Authentication
# ---------------------------------------------------------------------------


def sign_up(request):
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save()
            auth_login(request, user)
            return redirect("/")
    else:
        form = RegisterForm()
    return render(request, "registration/sign_up.html", {"form": form})


def login_view(request):
    if request.method == "POST":
        form = LoginForm(request.POST)
        if form.is_valid():
            user = authenticate(
                request,
                username=form.cleaned_data["username"],
                password=form.cleaned_data["password"],
            )
            if user is not None:
                auth_login(request, user)
                return redirect("/")
            else:
                messages.error(request, "Invalid username or password.")
    else:
        form = LoginForm()
    return render(request, "registration/login.html", {"form": form})
