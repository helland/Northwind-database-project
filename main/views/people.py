"""Customers, employees and the organisation. Only for the office."""

from django.http import HttpRequest, HttpResponse
from django.shortcuts import get_object_or_404, render

from portal.services.quotes import get_all_quotes

from ..figures import sales_figures
from ..roles import SEE_OFFICE, only_for
from ..services import people, sales
from ..services.orders import get_all_orders


@only_for(SEE_OFFICE)
def customers_view(request: HttpRequest) -> HttpResponse:
    return render(request, "main/customers_view.html", {
        "customers": people.get_all_customers(),
    })


@only_for(SEE_OFFICE)
def customer_view(request: HttpRequest, customer_id: str) -> HttpResponse:
    """One customer with every order and quote."""
    customer = get_object_or_404(people.get_all_customers(), pk=customer_id)
    return render(request, "main/customer_view.html", {
        "customer": customer,
        "figures": sales_figures(sales.totals_for(order__customer=customer)),
        "orders": get_all_orders().filter(customer=customer),
        "cancelled_orders": customer.cancelled_orders.select_related("cancelled_by"),
        "quotes": get_all_quotes().filter(customer=customer),
    })


@only_for(SEE_OFFICE)
def demographics_view(request: HttpRequest) -> HttpResponse:
    return render(request, "main/customer_demographics_view.html", {
        "demographics": people.get_all_demographics(),
    })


@only_for(SEE_OFFICE)
def employees_view(request: HttpRequest) -> HttpResponse:
    return render(request, "main/employees_view.html", {
        "employees": people.get_all_employees(),
    })


@only_for(SEE_OFFICE)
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


@only_for(SEE_OFFICE)
def organisation_view(request: HttpRequest) -> HttpResponse:
    """Who reports to whom, and who covers which territory."""
    return render(request, "main/organisation.html", {
        "organisation": people.get_organisation(),
        "territories": people.get_all_territories(),
    })
