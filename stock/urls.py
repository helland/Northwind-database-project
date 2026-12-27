"""URL configuration for purchases and stock."""

from django.urls import path

from . import views

urlpatterns = [
    path("purchases/", views.purchases_view, name="purchases"),
    path("purchases/what-to-buy/", views.what_to_buy_view, name="what-to-buy"),
    path("purchases/new/<int:supplier_id>/", views.new_purchase_view, name="new-purchase"),
    path("purchases/<int:purchase_id>/", views.purchase_view, name="purchase"),
    path("purchases/<int:purchase_id>/receive/", views.receive_goods_view, name="receive-goods"),
    path("purchases/<int:purchase_id>/cancel/", views.cancel_purchase_view, name="cancel-purchase"),
    path("products/<int:product_id>/stock/", views.stock_history_view, name="stock-history"),
    path("products/<int:product_id>/stock/count/", views.count_stock_view, name="count-stock"),
]
