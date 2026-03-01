"""URL configuration for the main application."""

from django.urls import path

from . import views

urlpatterns = [
    # Public pages
    path("", views.home, name="home"),
    path("products/", views.products_view, name="products"),
    path("suppliers/", views.suppliers_view, name="suppliers"),
    path("categories/", views.categories_view, name="categories"),
    path("shippers/", views.shippers_view, name="shippers"),
    # Authenticated data pages
    path("orders/", views.orders_view, name="orders"),
    path("customers/", views.customers_view, name="customers"),
    path("employees/", views.employees_view, name="employees"),
    path("demographics/", views.demographics_view, name="demographics"),
    # Statistics
    path("statistics/", views.statistics_dashboard, name="stats-dashboard"),
    path("statistics/employee-sales/", views.employee_sales_view, name="stats-employee-sales"),
    path("statistics/sales-by-category/", views.sales_by_category_view, name="stats-sales-by-category"),
    path("statistics/vendor-revenue/", views.vendor_revenue_view, name="stats-vendor-revenue"),
    path("statistics/monthly-sales/", views.monthly_sales_view, name="stats-monthly-sales"),
    path("statistics/avg-order-value/", views.avg_order_value_view, name="stats-avg-order-value"),
    path("statistics/delivery-times/", views.delivery_times_view, name="stats-delivery-times"),
    path("statistics/top-products/", views.top_products_view, name="stats-top-products"),
    path("statistics/inventory/", views.inventory_view, name="stats-inventory"),
    # Product list management
    path("create-product-list/", views.create_product_list, name="create-product-list"),
    path("save-product-list/", views.save_product_list, name="save-product-list"),
    # Authentication
    path("login/", views.login_view, name="login"),
    path("sign-up/", views.sign_up, name="sign-up"),
]
