"""URL configuration for the account application."""

from django.urls import path

from . import views

urlpatterns = [
    path("product-lists/", views.my_product_lists, name="product-lists"),
    path(
        "product-lists/list-details/<int:product_list_id>/",
        views.view_product_list,
        name="product-list-details",
    ),
    path(
        "product-lists/list-details/<int:product_list_id>/add/",
        views.add_product,
        name="add-product",
    ),
    path(
        "product-lists/list-details/<int:product_list_id>/rename/",
        views.rename_product_list,
        name="rename-product-list",
    ),
    path(
        "product-lists/list-details/<int:product_list_id>/delete/",
        views.delete_product_list,
        name="delete-product-list",
    ),
    path("product-lists/add/<int:product_id>/", views.add_to_list, name="add-to-product-list"),
]
