"""
The statistics pages.

Each page is a ``ReportView`` that names its rows, columns, chart and filters. The base class does
the rest: it reads the filters, compares with the year before and writes the CSV file.

The most useful columns come first, because a narrow screen hides the others from the right.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable
from decimal import Decimal
from typing import Any

from django.contrib.auth.mixins import PermissionRequiredMixin
from django.http import HttpRequest, HttpResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils.text import slugify
from django.views.generic import TemplateView

from stock.models import StockStatus
from stock.services import inventory
from stock.services.inventory import StockLevel

from .. import formats
from ..charts import Chart, next_month
from ..figures import Figure, sales_figures
from ..forms import ReportFilterForm
from ..roles import SEE_OFFICE, only_for
from ..services import sales
from ..services.orders import count_orders
from ..services.sales import DiscountGroup, SalesFilter
from ..tables import Column, Table

TOP_PRODUCTS = 20

Row = dict[str, Any]

ORDERS = Column("Orders", "orders", formats.count)
UNITS = Column("Units sold", "units", formats.count)
REVENUE = Column("Revenue", "revenue", formats.money)
REVENUE_BEFORE = Column("Year before", "revenue_before", formats.money)
CHANGE = Column("Change", "change", formats.change)


class ReportView(PermissionRequiredMixin, TemplateView):
    """A statistics page: filters, key figures, a chart and a table that also comes as CSV."""

    permission_required = SEE_OFFICE
    template_name = "main/statistics/report.html"
    do_not_call_in_templates = True

    title: str
    icon: str
    intro: str
    url_name: str
    filters: tuple[str, ...] = ("start", "end", "country", "category")
    columns: tuple[Column, ...]
    columns_before: tuple[Column, ...] = (REVENUE_BEFORE, CHANGE)
    chart: Chart
    get_rows: Callable[[SalesFilter], list[Row]]

    form: ReportFilterForm

    def get(self, request: HttpRequest, *args: Any, **kwargs: Any) -> HttpResponse:
        self.form = ReportFilterForm(request.GET, uses=self.filters)
        if not self.form.is_valid():
            return self.render_to_response(self.get_context_data(), status=400)
        sales_filter = self.form.sales_filter()
        comparison = self.get_comparison(sales_filter)
        rows = self.get_rows(sales_filter)
        table = Table(self.get_columns() + (self.columns_before if comparison else ()), rows)
        if request.GET.get("format") == "csv":
            return table.to_csv(slugify(self.title))
        return self.render_to_response(self.get_context_data(
            table=table,
            comparison=comparison,
            chart=self.get_chart(rows, with_year_before=comparison is not None),
            figures=self.get_figures(sales_filter, rows),
        ))

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        years = sales.get_years() if "start" in self.filters else []
        return super().get_context_data(report=self, form=self.form, years=years, **kwargs)

    def get_comparison(self, sales_filter: SalesFilter) -> sales.Comparison | None:
        """The year before, if the visitor chose a period and there were orders a year earlier."""
        if not (self.columns_before and sales_filter.has_period):
            return None
        return _with_orders_before(sales_filter.comparison)

    def get_columns(self) -> tuple[Column, ...]:
        return self.columns

    def get_chart(self, rows: list[Row], *, with_year_before: bool) -> dict[str, Any]:
        return self.chart.draw(rows, with_year_before=with_year_before)

    def get_figures(self, sales_filter: SalesFilter, rows: list[Row]) -> list[Figure]:
        return sales_figures(sales.totals(sales_filter))


def _with_orders_before(comparison: sales.Comparison | None) -> sales.Comparison | None:
    return comparison if comparison and comparison.first_order_before else None


class MonthlySalesView(ReportView):
    title = "Monthly sales"
    icon = "calendar3"
    intro = "Orders and revenue per month, next to the same month one year earlier."
    url_name = "stats-monthly-sales"
    columns = (Column("Month", "month", formats.month), ORDERS, UNITS, REVENUE)
    chart = Chart("Revenue per month", "month", step=next_month, show_name=formats.month)
    get_rows = staticmethod(sales.by_month)

    def get_comparison(self, sales_filter: SalesFilter) -> sales.Comparison | None:
        """A month has a year before it, also when the visitor chose no period."""
        return _with_orders_before(sales_filter.comparison)


class EmployeeSalesView(ReportView):
    title = "Employee sales"
    icon = "person-badge"
    intro = "Revenue and number of orders handled by each employee."
    url_name = "stats-employee-sales"
    columns = (Column("Employee", "employee", page="employee", page_id="employee_id"), ORDERS, REVENUE)
    chart = Chart("Revenue per employee", "employee")
    get_rows = staticmethod(sales.by_employee)


class SalesByCategoryView(ReportView):
    title = "Sales by category"
    icon = "tags"
    intro = "Units sold and revenue for each product category."
    url_name = "stats-sales-by-category"
    filters = ("start", "end", "country")
    columns = (Column("Category", "category", page="category", page_id="category_id"), UNITS, REVENUE)
    chart = Chart("Revenue per category", "category")
    get_rows = staticmethod(sales.by_category)


class SalesByCountryView(ReportView):
    title = "Sales by country"
    icon = "globe"
    intro = "Orders and revenue for each country the customers are in."
    url_name = "stats-sales-by-country"
    filters = ("start", "end", "category")
    columns = (Column("Country", "country"), ORDERS, UNITS, REVENUE)
    chart = Chart("Revenue per country", "country")
    get_rows = staticmethod(sales.by_country)


class VendorRevenueView(ReportView):
    title = "Vendor revenue"
    icon = "truck"
    intro = "What the products of each supplier brought in."
    url_name = "stats-vendor-revenue"
    columns = (Column("Supplier", "supplier", page="supplier", page_id="supplier_id"), UNITS, REVENUE)
    chart = Chart("Revenue per supplier", "supplier")
    get_rows = staticmethod(sales.by_supplier)


class TopProductsView(ReportView):
    title = "Top products"
    icon = "trophy"
    intro = f"The {TOP_PRODUCTS} products with the highest revenue."
    url_name = "stats-top-products"
    columns = (Column("Product", "product_name", page="product", page_id="product_id"), UNITS, REVENUE)
    chart = Chart("Revenue per product", "product_name")

    def get_rows(self, sales_filter: SalesFilter) -> list[Row]:
        return sales.by_product(sales_filter, limit=TOP_PRODUCTS)


class AverageOrderValueView(ReportView):
    title = "Average order value"
    icon = "people"
    intro = "What an order of each customer is worth on average, without freight."
    url_name = "stats-avg-order-value"
    filters = ("start", "end", "country")
    columns = (
        Column("Customer", "customer", page="customer", page_id="customer_id"),
        ORDERS,
        Column("Average order", "average", formats.money),
    )
    columns_before = (Column("Year before", "average_before", formats.money), CHANGE)
    chart = Chart("Average order per customer", "customer", "average", "Average order")
    get_rows = staticmethod(sales.average_order_value)


class DiscountsView(ReportView):
    title = "Discounts"
    icon = "percent"
    intro = "Who gives discounts, on what, and what they cost compared with the full price."
    url_name = "stats-discounts"
    filters = ("group", "start", "end", "country", "category")
    columns_before = ()
    chart = Chart("Cost of discounts", "name", "cost", "Cost")

    @property
    def group(self) -> DiscountGroup:
        return DiscountGroup(self.form.cleaned_data["group"] or DiscountGroup.EMPLOYEE)

    def get_rows(self, sales_filter: SalesFilter) -> list[Row]:
        return sales.discounts(sales_filter, self.group)

    def get_columns(self) -> tuple[Column, ...]:
        return (
            Column(str(self.group.label), "name", page=self.group.value, page_id="group_id"),
            Column("Cost", "cost", formats.money),
            Column("Average discount", "average_discount", formats.percent),
            Column("Full price", "full_price", formats.money),
            Column("Order lines", "lines", formats.count),
            Column("With discount", "discounted_lines", formats.count),
            Column("Share", "share", formats.percent),
        )

    def get_figures(self, sales_filter: SalesFilter, rows: list[Row]) -> list[Figure]:
        lines, discounted_lines, full_price, cost = (
            sum(row[key] for row in rows)
            for key in ("lines", "discounted_lines", "full_price", "cost")
        )
        return [
            Figure("Cost of discounts", formats.money(cost)),
            Figure("Part of the full price", _share(cost, full_price)),
            Figure("Order lines with a discount", _share(discounted_lines, lines)),
        ]


class DeliveryTimesView(ReportView):
    title = "Delivery times"
    icon = "send"
    intro = "Days from order to shipping, late deliveries and freight for each shipping company."
    url_name = "stats-delivery-times"
    template_name = "main/statistics/delivery_times.html"
    filters = ("start", "end", "country")
    columns = (
        Column("Shipper", "shipper"),
        Column("Average days", "average_days", formats.one_decimal),
        Column("Shipped", "shipped", formats.count),
        Column("Shipped late", "late", formats.count),
        Column("Late share", "late_share", formats.percent),
        Column("Still open", "still_open", formats.count),
        Column("Freight", "total_freight", formats.money),
        Column("Average freight", "average_freight", formats.money),
    )
    columns_before = ()
    chart = Chart("Average days from order to shipping", "shipper", "average_days", "Days", "days")
    get_rows = staticmethod(sales.deliveries)

    def get_figures(self, sales_filter: SalesFilter, rows: list[Row]) -> list[Figure]:
        shipped, late, still_open, freight = (
            sum(row[key] for row in rows)
            for key in ("shipped", "late", "still_open", "total_freight")
        )
        return [
            Figure("Shipped", formats.count(shipped)),
            Figure("Shipped late", formats.count(late), f"{_share(late, shipped)} of shipped orders"),
            Figure("Still open", formats.count(still_open)),
            Figure("Freight", formats.money(freight)),
        ]

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        if self.form.is_valid():
            kwargs["late_shippers"] = [
                row for row in kwargs["table"].rows if row["late"] and row["shipper_id"]
            ]
        return super().get_context_data(**kwargs)


class InventoryView(ReportView):
    title = "Inventory"
    icon = "box-seam"
    intro = "What is in stock, what it is worth and what to buy more of."
    url_name = "stats-inventory"
    template_name = "main/statistics/inventory.html"
    filters = ("category",)
    columns = (
        Column("Product", "product", page="product", page_id="product_id"),
        Column("Status", "status", formats.status),
        Column("In stock", "in_stock", formats.count),
        Column("On order", "on_order", formats.count),
        Column("Days left", "days_left", formats.count),
        Column(f"Sold in {inventory.SALES_DAYS} days", "sold", formats.count),
        Column("Reorder level", "reorder_level", formats.count),
        Column("Price", "price", formats.money),
        Column("Stock value", "stock_value", formats.money),
        Column("Category", "category", page="category", page_id="category_id"),
        Column("Supplier", "supplier", page="supplier", page_id="supplier_id"),
    )
    columns_before = ()
    chart = Chart("Stock value per category", "category", "stock_value", "Stock value")

    levels: list[StockLevel]

    def get_rows(self, sales_filter: SalesFilter) -> list[Row]:
        self.levels = inventory.get_levels(category_id=sales_filter.category_id)
        return [
            {
                "product_id": level.product.pk,
                "product": level.product.product_name,
                "category_id": level.product.category_id,
                "category": level.product.category.category_name if level.product.category else "",
                "supplier_id": level.product.supplier_id,
                "supplier": level.product.supplier.company_name if level.product.supplier else "",
                "price": level.product.unit_price,
                "in_stock": level.in_stock,
                "on_order": level.on_order,
                "days_left": level.days_left,
                "sold": level.sold,
                "reorder_level": level.reorder_level,
                "stock_value": level.product.stock_value,
                "status": level.status,
            }
            for level in self.levels
        ]

    def get_chart(self, rows: list[Row], *, with_year_before: bool) -> dict[str, Any]:
        values: dict[str, Decimal] = defaultdict(Decimal)
        for row in rows:
            values[row["category"]] += row["stock_value"]
        ranked = sorted(values.items(), key=lambda item: item[1], reverse=True)
        return self.chart.draw([{"category": name, "stock_value": value} for name, value in ranked])

    def get_figures(self, sales_filter: SalesFilter, rows: list[Row]) -> list[Figure]:
        statuses = [row["status"] for row in rows]
        discontinued = (
            row["stock_value"] for row in rows if row["status"] == StockStatus.DISCONTINUED
        )
        return [
            Figure("Stock value", formats.money(sum(row["stock_value"] for row in rows))),
            Figure("In discontinued products", formats.money(sum(discontinued))),
            Figure("Products to reorder", formats.count(statuses.count(StockStatus.REORDER))),
            Figure("Products on order", formats.count(statuses.count(StockStatus.ON_ORDER))),
        ]

    def get_context_data(self, **kwargs: Any) -> dict[str, Any]:
        if self.form.is_valid():
            kwargs["purchases"] = inventory.suggest_purchases(self.levels)
        return super().get_context_data(**kwargs)


REPORTS = (
    MonthlySalesView,
    SalesByCategoryView,
    TopProductsView,
    SalesByCountryView,
    EmployeeSalesView,
    AverageOrderValueView,
    VendorRevenueView,
    DiscountsView,
    DeliveryTimesView,
    InventoryView,
)


def _share(part: Decimal | int, whole: Decimal | int) -> str:
    return formats.percent(100 * part / whole if whole else None)


@only_for(SEE_OFFICE)
def statistics_dashboard(request: HttpRequest) -> HttpResponse:
    """Key figures, two charts and a card for every statistics page."""
    everything = SalesFilter()
    orders = count_orders()
    order_list = reverse("orders")
    return render(request, "main/statistics/dashboard.html", {
        "figures": [
            Figure("Revenue", formats.money(sales.totals(everything)["revenue"])),
            Figure("Orders", formats.count(orders["all"]), url=order_list),
            Figure("Open orders", formats.count(orders["open"]), url=f"{order_list}?status=open"),
            Figure(
                "Stock value",
                formats.money(inventory.get_stock_value()),
                url=reverse(InventoryView.url_name),
            ),
        ],
        "charts": [
            (report, report.chart.draw(report.get_rows(everything)))
            for report in (MonthlySalesView, SalesByCategoryView)
        ],
        "reports": REPORTS,
    })
