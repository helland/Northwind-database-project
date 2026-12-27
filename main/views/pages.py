"""The front page and the search page."""

from django.http import HttpRequest, HttpResponse
from django.shortcuts import redirect, render
from django.urls import reverse

from portal.services.quotes import count_quotes
from simulation.models import Simulation
from stock.services import inventory
from stock.services.purchases import count_purchases

from .. import formats
from ..figures import Figure
from ..roles import SEE_OFFICE
from ..services.orders import count_orders
from ..services.search import search


def home(request: HttpRequest) -> HttpResponse:
    """The front page. The office sees what there is to do, and customers have their own."""
    if request.user.has_perm(SEE_OFFICE):
        return render(request, "main/home.html", {
            "figures": _to_do(),
            "simulation": Simulation.objects.first(),
        })
    if hasattr(request.user, "customer_access"):
        return redirect("portal")
    return render(request, "main/home.html")


def _to_do() -> list[Figure]:
    orders, purchases = count_orders(), count_purchases()
    to_buy = [level for level in inventory.get_levels() if level.to_buy]
    return [
        Figure(
            "Open orders",
            formats.count(orders["open"]),
            f"{formats.count(orders['overdue'])} overdue",
            url=reverse("orders", query={"status": "open"}),
        ),
        Figure(
            "Purchases on their way",
            formats.count(purchases["open"]),
            f"{formats.count(purchases['overdue'])} overdue",
            url=reverse("purchases", query={"status": "open"}),
        ),
        Figure("Products to buy", formats.count(len(to_buy)), url=reverse("what-to-buy")),
        Figure(
            "Quotes to answer",
            formats.count(count_quotes()["to_answer"]),
            url=reverse("quotes", query={"status": "to_answer"}),
        ),
    ]


def search_view(request: HttpRequest) -> HttpResponse:
    """Hits in everything this visitor may see."""
    text = request.GET.get("q", "").strip()
    return render(request, "main/search.html", {
        "text": text,
        "found": search(text, include_office=request.user.has_perm(SEE_OFFICE)),
    })
