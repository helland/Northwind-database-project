"""Customers, employees and the organisation. Only for members."""

from django.contrib.auth.decorators import login_required
from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, render

from ..figures import sales_figures
from ..services import people, sales
from ..services.orders import get_all_orders


@login_required
def customers_view(request: HttpRequest) -> HttpResponse:
    return render(request, "main/customers_view.html", {
        "customers": people.get_all_customers(),
    })


@login_required
def customer_view(request: HttpRequest, customer_id: str) -> HttpResponse:
    """One customer with every order they placed."""
    customer = get_object_or_404(people.get_all_customers(), pk=customer_id)
    return render(request, "main/customer_view.html", {
        "customer": customer,
        "figures": sales_figures(sales.totals_for(order__customer=customer)),
        "orders": get_all_orders().filter(customer=customer),
    })


@login_required
def demographics_view(request: HttpRequest) -> HttpResponse:
    return render(request, "main/customer_demographics_view.html", {
        "demographics": people.get_all_demographics(),
    })


@login_required
def employees_view(request: HttpRequest) -> HttpResponse:
    return render(request, "main/employees_view.html", {
        "employees": people.get_all_employees(),
    })


@login_required
def employee_view(request: HttpRequest, employee_id: int) -> HttpResponse:
    """One employee with their team, territories and orders."""
    employee = get_object_or_404(people.get_all_employees(), pk=employee_id)
    return render(request, "main/employee_view.html", {
        "employee": employee,
        "team": people.get_all_employees().filter(reports_to=employee),
        "territories": people.get_all_territories().filter(employees__employee=employee),
        "figures": sales_figures(sales.totals_for(order__employee=employee)),
        "orders": get_all_orders().filter(employee=employee),
    })


@login_required
def organisation_view(request: HttpRequest) -> HttpResponse:
    """Who reports to whom, and who covers which territory."""
    return render(request, "main/organisation.html", {
        "organisation": people.get_organisation(),
        "territories": people.get_all_territories(),
    })
