"""Keeps the pages of the portal for customers."""

from __future__ import annotations

from collections.abc import Callable
from functools import wraps
from typing import Any

from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.http import HttpRequest, HttpResponse

View = Callable[..., HttpResponse]


def customer_only(view: View) -> View:
    """Pass the customer of this account to the view, which shows nothing of anyone else."""

    @login_required
    @wraps(view)
    def view_for_customer(request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        access = getattr(request.user, "customer_access", None)
        if access is None:
            raise PermissionDenied
        return view(request, access.customer, *args, **kwargs)

    return view_for_customer
