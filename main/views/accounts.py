"""Signing up, signing in and changing your password."""

from django.contrib.auth import login
from django.contrib.auth.views import LoginView, PasswordChangeView
from django.contrib.messages.views import SuccessMessageMixin
from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse_lazy

from ..forms import RegisterForm, SignInForm


class SignInView(LoginView):
    """Goes on to the page the visitor came for."""

    authentication_form = SignInForm
    redirect_authenticated_user = True


class ChangePasswordView(SuccessMessageMixin, PasswordChangeView):
    template_name = "registration/change_password.html"
    success_url = reverse_lazy("home")
    success_message = "Your password is changed."


def sign_up(request: HttpRequest) -> HttpResponse:
    if request.user.is_authenticated:
        return redirect("home")
    form = RegisterForm(request.POST or None)
    if form.is_valid():
        login(request, form.save())
        return redirect("home")
    return render(request, "registration/sign_up.html", {"form": form})
