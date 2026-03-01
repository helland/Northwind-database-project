"""Forms for the Northwind main application."""

from __future__ import annotations

from django import forms
from django.contrib.auth.forms import UserCreationForm
from django.contrib.auth.models import User

from .models import Product


class RegisterForm(UserCreationForm):
    """User registration with required email field."""

    email = forms.EmailField(required=True)

    class Meta:
        model = User
        fields = ["username", "email", "password1", "password2"]


class LoginForm(forms.Form):
    """Simple username / password login."""

    username = forms.CharField(
        max_length=150,
        widget=forms.TextInput(attrs={"class": "form-control", "placeholder": "Username"}),
    )
    password = forms.CharField(
        widget=forms.PasswordInput(attrs={"class": "form-control", "placeholder": "Password"}),
    )


class ProductSelectionForm(forms.Form):
    """Select a product and optional list name when building a product list."""

    product = forms.ModelChoiceField(
        queryset=Product.objects.all(),
        empty_label="Select a product",
    )
    list_name = forms.CharField(
        max_length=255,
        required=False,
        label="List name",
    )
