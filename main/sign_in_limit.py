"""
A limit on wrong passwords.

One address gets ``MAX_ATTEMPTS`` tries for one name within ``WINDOW_SECONDS``. The count is kept in
Django's cache. The cache in ``settings.py`` lives in memory, so with several server processes each
of them counts for itself.
"""

from __future__ import annotations

import hashlib
from typing import Any

from django import forms
from django.conf import settings
from django.core.cache import cache
from django.http import HttpRequest

MAX_ATTEMPTS = 5
WINDOW_SECONDS = 5 * 60


class SignInLimitMixin:
    """Makes a Django sign-in form stop checking passwords after too many wrong ones."""

    def clean(self) -> dict[str, Any]:
        username = self.cleaned_data.get("username")
        if not (username and self.cleaned_data.get("password")):
            return super().clean()
        attempts = _attempts_key(self.request, username)
        # Counting before the password is checked also stops many requests at the same moment
        cache.add(attempts, 0, WINDOW_SECONDS)
        if cache.incr(attempts) > MAX_ATTEMPTS:
            raise forms.ValidationError(
                f"Too many wrong passwords. Try again in {WINDOW_SECONDS // 60} minutes.",
                code="too_many_attempts",
            )
        cleaned_data = super().clean()
        cache.delete(attempts)
        return cleaned_data


def _attempts_key(request: HttpRequest, username: str) -> str:
    visitor = f"{_client_address(request)} {username}"
    return f"sign-in-attempts-{hashlib.sha256(visitor.encode()).hexdigest()}"


def _client_address(request: HttpRequest) -> str:
    """The visitor's address. Behind your own proxy it is the last one in the forwarded list."""
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if settings.BEHIND_PROXY and forwarded:
        return forwarded.rsplit(",", 1)[-1].strip()
    return request.META.get("REMOTE_ADDR", "")
