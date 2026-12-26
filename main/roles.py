"""
Who may do what with the orders placed on this site.

The roles are Django groups. An administrator gives them to people in the admin, under Users.
Everyone who is signed in may look at orders, and a superuser may do everything.
"""

from __future__ import annotations

from typing import Any

from django.contrib.auth.models import Group, Permission

PLACE_ORDERS = "main.add_placedorder"
SHIP_ORDERS = "main.change_placedorder"
CANCEL_ORDERS = "main.delete_placedorder"

ROLES = {
    "Sales": (PLACE_ORDERS, CANCEL_ORDERS),
    "Warehouse": (SHIP_ORDERS,),
}


def create_roles(using: str, **kwargs: Any) -> None:
    """Create the roles and give a role without permissions its own. Runs after every migrate."""
    for name, permissions in ROLES.items():
        role, _ = Group.objects.using(using).get_or_create(name=name)
        if not role.permissions.exists():
            codenames = [permission.removeprefix("main.") for permission in permissions]
            role.permissions.set(
                Permission.objects.using(using).filter(
                    content_type__app_label="main", codename__in=codenames
                )
            )
