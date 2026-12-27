"""
Who may see and do what.

The roles are Django groups. An administrator gives them to people in the admin, under Users. An
account without a role can only make product lists, and a superuser may do everything. Customers
have no role, see ``portal.decorators``.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from django.apps import apps
from django.contrib.auth.decorators import login_required, permission_required
from django.contrib.auth.management import create_permissions
from django.contrib.auth.models import Group, Permission
from django.db.models import Q

View = Callable[..., Any]

SEE_OFFICE = "main.view_order"
PLACE_ORDERS = "main.add_placedorder"
SHIP_ORDERS = "main.change_placedorder"
CANCEL_ORDERS = "main.delete_placedorder"
PLACE_PURCHASES = "stock.add_purchase"
RECEIVE_GOODS = "stock.change_purchase"
CANCEL_PURCHASES = "stock.delete_purchase"
COUNT_STOCK = "stock.add_stockmovement"
INVITE_CUSTOMERS = "portal.add_customeraccess"
REMOVE_CUSTOMERS = "portal.delete_customeraccess"
ANSWER_QUOTES = "portal.change_quote"

ROLES = {
    "Office": (SEE_OFFICE,),
    "Sales": (
        SEE_OFFICE,
        PLACE_ORDERS,
        CANCEL_ORDERS,
        INVITE_CUSTOMERS,
        REMOVE_CUSTOMERS,
        ANSWER_QUOTES,
    ),
    "Purchasing": (SEE_OFFICE, PLACE_PURCHASES, CANCEL_PURCHASES),
    "Warehouse": (SEE_OFFICE, SHIP_ORDERS, RECEIVE_GOODS, COUNT_STOCK),
}


def only_for(permission: str) -> Callable[[View], View]:
    """Keep a page for people with this permission. Visitors are asked to sign in first."""

    def decorate(view: View) -> View:
        return login_required(permission_required(permission, raise_exception=True)(view))

    return decorate


def create_roles(using: str, **kwargs: Any) -> None:
    """Create the roles and give a role without permissions its own. Runs after every migrate."""
    for name, names in ROLES.items():
        role, _ = Group.objects.using(using).get_or_create(name=name)
        if not role.permissions.exists():
            role.permissions.set(_find_permissions(names, using))


def _find_permissions(names: tuple[str, ...], using: str) -> list[Permission]:
    wanted = Q()
    for name in names:
        app_label, codename = name.split(".")
        # Django creates the permissions app by app, and this may run before it got to this one
        create_permissions(apps.get_app_config(app_label), using=using, verbosity=0)
        wanted |= Q(content_type__app_label=app_label, codename=codename)
    return list(Permission.objects.using(using).filter(wanted))
