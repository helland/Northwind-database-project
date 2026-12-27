"""URL configuration for the customer portal."""

from django.urls import path

from .views import join, office, orders, quotes

urlpatterns = [
    # For customers
    path("portal/", orders.overview, name="portal"),
    path("portal/orders/", orders.my_orders_view, name="my-orders"),
    path("portal/orders/new/", orders.place_order_view, name="place-order"),
    path("portal/orders/<int:order_id>/", orders.my_order_view, name="my-order"),
    path("portal/orders/<int:order_id>/cancel/", orders.cancel_my_order_view, name="cancel-my-order"),
    path("portal/quotes/", quotes.my_quotes_view, name="my-quotes"),
    path("portal/quotes/new/", quotes.ask_for_quote_view, name="ask-for-quote"),
    path("portal/quotes/<int:quote_id>/", quotes.my_quote_view, name="my-quote"),
    path("portal/quotes/<int:quote_id>/accept/", quotes.accept_quote_view, name="accept-quote"),
    path("portal/quotes/<int:quote_id>/decline/", quotes.decline_quote_view, name="decline-quote"),
    path("portal/join/<str:token>/", join.join_view, name="join-portal"),
    # For the office
    path("quotes/", office.quotes_view, name="quotes"),
    path("quotes/<int:quote_id>/", office.quote_view, name="quote"),
    path("quotes/<int:quote_id>/offer/", office.offer_quote_view, name="offer-quote"),
    path("quotes/<int:quote_id>/refuse/", office.refuse_quote_view, name="refuse-quote"),
    path("customers/<str:customer_id>/portal/", office.customer_access_view, name="customer-access"),
    path(
        "customers/<str:customer_id>/portal/<int:access_id>/remove/",
        office.remove_access_view,
        name="remove-access",
    ),
]
