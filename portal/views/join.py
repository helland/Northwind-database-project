"""The page behind the personal link that Northwind sends to a customer."""

from __future__ import annotations

from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.models import User
from django.db import transaction
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render

from main.forms import RegisterForm
from main.roles import SEE_OFFICE

from ..services import access


def join_view(request: HttpRequest, token: str) -> HttpResponse:
    """Give access to a new account, or to the one that is signed in."""
    try:
        invitation = access.get_invitation(token)
        if request.user.is_authenticated:
            can_connect = _can_connect(request.user)
            if request.method == "POST" and can_connect:
                access.join(token, request.user)
                return _welcome(request)
            return render(request, "portal/connect.html", {
                "invitation": invitation,
                "can_connect": can_connect,
            })
        form = RegisterForm(request.POST or None)
        if form.is_valid():
            # Without access there should be no account either
            with transaction.atomic():
                user = form.save()
                access.join(token, user)
            login(request, user)
            return _welcome(request)
    except access.InvitationNotValid:
        return render(request, "portal/link_not_valid.html", status=404)
    return render(request, "portal/join.html", {"invitation": invitation, "form": form})


def _can_connect(user: User) -> bool:
    """People who work at Northwind see the office, and an account belongs to one customer."""
    return not user.has_perm(SEE_OFFICE) and not hasattr(user, "customer_access")


def _welcome(request: HttpRequest) -> HttpResponse:
    messages.success(request, "Welcome. From now on you find your orders here.")
    return redirect("portal")
