"""URL configuration for the main application."""

from django.contrib.auth.views import LogoutView
from django.urls import path

from .views import accounts, catalogue, orders, pages, people, reports

urlpatterns = [
    # Public pages
    path("", pages.home, name="home"),
    path("search/", pages.search_view, name="search"),
    path("products/", catalogue.products_view, name="products"),
    path("products/<int:product_id>/", catalogue.product_view, name="product"),
    path("suppliers/", catalogue.suppliers_view, name="suppliers"),
    path("suppliers/<int:supplier_id>/", catalogue.supplier_view, name="supplier"),
    path("categories/", catalogue.categories_view, name="categories"),
    path("categories/<int:category_id>/", catalogue.category_view, name="category"),
    path("shippers/", catalogue.shippers_view, name="shippers"),
    # Orders
    path("orders/", orders.orders_view, name="orders"),
    path("orders/new/", orders.new_order_view, name="new-order"),
    path("orders/<int:order_id>/", orders.order_view, name="order"),
    path("orders/<int:order_id>/ship/", orders.ship_order_view, name="ship-order"),
    path("orders/<int:order_id>/cancel/", orders.cancel_order_view, name="cancel-order"),
    # Customers and employees
    path("customers/", people.customers_view, name="customers"),
    path("customers/<str:customer_id>/", people.customer_view, name="customer"),
    path("demographics/", people.demographics_view, name="demographics"),
    path("employees/", people.employees_view, name="employees"),
    path("employees/<int:employee_id>/", people.employee_view, name="employee"),
    path("organisation/", people.organisation_view, name="organisation"),
    # Statistics
    path("statistics/", reports.statistics_dashboard, name="stats-dashboard"),
    path("statistics/employee-sales/", reports.EmployeeSalesView.as_view(), name="stats-employee-sales"),
    path("statistics/sales-by-category/", reports.SalesByCategoryView.as_view(), name="stats-sales-by-category"),
    path("statistics/sales-by-country/", reports.SalesByCountryView.as_view(), name="stats-sales-by-country"),
    path("statistics/vendor-revenue/", reports.VendorRevenueView.as_view(), name="stats-vendor-revenue"),
    path("statistics/monthly-sales/", reports.MonthlySalesView.as_view(), name="stats-monthly-sales"),
    path("statistics/avg-order-value/", reports.AverageOrderValueView.as_view(), name="stats-avg-order-value"),
    path("statistics/delivery-times/", reports.DeliveryTimesView.as_view(), name="stats-delivery-times"),
    path("statistics/top-products/", reports.TopProductsView.as_view(), name="stats-top-products"),
    path("statistics/discounts/", reports.DiscountsView.as_view(), name="stats-discounts"),
    path("statistics/inventory/", reports.InventoryView.as_view(), name="stats-inventory"),
    # Authentication
    path("login/", accounts.SignInView.as_view(), name="login"),
    path("logout/", LogoutView.as_view(), name="logout"),
    path("sign-up/", accounts.sign_up, name="sign-up"),
    path("password-change/", accounts.ChangePasswordView.as_view(), name="password-change"),
]
