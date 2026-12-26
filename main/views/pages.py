"""The front page and the search page."""

from django.http import HttpRequest, HttpResponse
from django.shortcuts import render

from ..services.search import search


def home(request: HttpRequest) -> HttpResponse:
    return render(request, "main/home.html")


def search_view(request: HttpRequest) -> HttpResponse:
    """Hits in everything this visitor may see."""
    text = request.GET.get("q", "").strip()
    return render(request, "main/search.html", {
        "text": text,
        "found": search(text, include_members_only=request.user.is_authenticated),
    })
