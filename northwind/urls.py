"""Root URL configuration for the Northwind project."""

from django.contrib import admin
from django.urls import include, path

urlpatterns = [
    path("admin/", admin.site.urls),
    path("account/", include("account.urls")),
    path("", include("main.urls")),
    path("", include("stock.urls")),
    path("", include("portal.urls")),
]
