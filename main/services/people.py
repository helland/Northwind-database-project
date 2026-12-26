"""Customers, employees and how the employees are organised."""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from django.db.models import QuerySet

from ..models import Customer, CustomerDemographic, Employee, Territory


@dataclass(frozen=True)
class Branch:
    """An employee in the organisation chart, with the branches of everyone who reports to them."""

    employee: Employee
    reports: list[Branch]


def get_all_customers() -> QuerySet[Customer]:
    return Customer.objects.order_by("company_name")


def get_customer_countries() -> list[str]:
    """Countries that have customers, in alphabetical order."""
    countries = Customer.objects.exclude(country=None).exclude(country="")
    return list(countries.order_by("country").values_list("country", flat=True).distinct())


def get_all_demographics() -> QuerySet[CustomerDemographic]:
    return CustomerDemographic.objects.order_by("customer_type_id")


def get_all_employees() -> QuerySet[Employee]:
    return Employee.objects.select_related("reports_to").order_by("last_name", "first_name")


def get_organisation() -> list[Branch]:
    """The organisation chart, from the people without a manager down."""
    reports = defaultdict(list)
    for employee in get_all_employees():
        reports[employee.reports_to_id].append(employee)

    def grow(employee: Employee) -> Branch:
        return Branch(employee, [grow(report) for report in reports[employee.pk]])

    return [grow(employee) for employee in reports[None]]


def get_all_territories() -> QuerySet[Territory]:
    """Territories with their region and the employees who cover them pre-loaded."""
    return (
        Territory.objects.select_related("region")
        .prefetch_related("employees__employee")
        .order_by("region__region_description", "territory_description")
    )
