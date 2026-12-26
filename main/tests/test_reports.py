"""Tests for the statistics pages. ``create_sales`` lists the orders behind the numbers."""

from __future__ import annotations

import csv
from datetime import date
from decimal import Decimal
from io import StringIO

from django.http import HttpResponse
from django.test import TestCase
from django.urls import reverse

from ..charts import MAX_BARS
from ..models import Customer, Shipper
from ..views.reports import REPORTS, TOP_PRODUCTS
from .factories import (
    create_customer,
    create_line,
    create_order,
    create_product,
    create_sales,
    create_user,
)
from .page_reader import read_links, read_table, read_text

YEAR_1998 = {"start": "1998-01-01", "end": "1998-12-31"}


def _figures(response: HttpResponse) -> dict[str, str]:
    return {figure.label: figure.value for figure in response.context["figures"]}


def _read_csv(response: HttpResponse) -> list[list[str]]:
    return list(csv.reader(StringIO(response.content.decode("utf-8-sig"))))


class ReportTestCase(TestCase):
    """Signed in, with the orders of ``create_sales``."""

    @classmethod
    def setUpTestData(cls):
        create_sales()
        cls.user = create_user()

    def setUp(self):
        self.client.force_login(self.user)


class ReportTablesTest(ReportTestCase):
    def test_every_report_shows_its_figures(self):
        tables = {
            "monthly-sales": [
                ["Month", "Orders", "Units sold", "Revenue", "Year before", "Change"],
                ["January 1997", "1", "13", "$168.61", "-", "-"],
                ["March 1997", "1", "3", "$60.85", "-", "-"],
                ["January 1998", "1", "20", "$360.00", "$168.61", "+113.5%"],
                ["March 1998", "1", "8", "$81.03", "$0.00", "-"],
            ],
            "employee-sales": [
                ["Employee", "Orders", "Revenue"],
                ["Andrew Fuller", "2", "$420.85"],
                ["Nancy Davolio", "2", "$249.64"],
            ],
            "sales-by-category": [
                ["Category", "Units sold", "Revenue"],
                ["Beverages", "30", "$504.00"],
                ["Condiments", "14", "$166.49"],
            ],
            "sales-by-country": [
                ["Country", "Orders", "Units sold", "Revenue"],
                ["Germany", "2", "33", "$528.61"],
                ["Sweden", "2", "11", "$141.88"],
            ],
            "vendor-revenue": [
                ["Supplier", "Units sold", "Revenue"],
                ["Exotic Liquids", "40", "$588.29"],
                ["Cajun Delights", "4", "$82.20"],
            ],
            "top-products": [
                ["Product", "Units sold", "Revenue"],
                ["Chai", "30", "$504.00"],
                ["Aniseed Syrup", "10", "$84.29"],
                ["Gumbo Mix", "4", "$82.20"],
            ],
            "avg-order-value": [
                ["Customer", "Orders", "Average order"],
                ["Alfreds", "2", "$264.31"],
                ["Berglunds", "2", "$70.94"],
            ],
            "discounts": [
                [
                    "Employee", "Cost", "Average discount", "Full price", "Order lines",
                    "With discount", "Share",
                ],
                ["Nancy Davolio", "$14.87", "5.6%", "$264.51", "4", "2", "50.0%"],
                ["Andrew Fuller", "$3.20", "0.8%", "$424.05", "2", "1", "50.0%"],
            ],
            "delivery-times": [
                [
                    "Shipper", "Average days", "Shipped", "Shipped late", "Late share",
                    "Still open", "Freight", "Average freight",
                ],
                ["Speedy Express", "3.0", "2", "0", "0.0%", "1", "$30.75", "$10.25"],
                ["United Package", "36.0", "1", "1", "100.0%", "0", "$5.00", "$5.00"],
            ],
            "inventory": [
                [
                    "Product", "Status", "In stock", "On order", "Reorder level", "Price",
                    "Stock value", "Category", "Supplier",
                ],
                ["Chai", "In stock", "39", "0", "10", "$18.00", "$702.00", "Beverages", "Exotic Liquids"],
                ["Aniseed Syrup", "On order", "13", "70", "25", "$10.00", "$130.00", "Condiments", "Exotic Liquids"],
                ["Gumbo Mix", "Reorder", "5", "0", "5", "$21.35", "$106.75", "Condiments", "Cajun Delights"],
                ["Tofu", "Discontinued", "2", "0", "0", "$23.25", "$46.50", "Produce", "Mayumi's"],
            ],
        }
        self.assertEqual(len(tables), len(REPORTS))
        for page, table in tables.items():
            with self.subTest(page=page):
                self.assertEqual(read_table(self.client.get(f"/statistics/{page}/")), table)

    def test_a_period_adds_the_year_before(self):
        tables = {
            "employee-sales": [
                ["Employee", "Orders", "Revenue", "Year before", "Change"],
                ["Andrew Fuller", "1", "$360.00", "$0.00", "-"],
                ["Nancy Davolio", "1", "$81.03", "$168.61", "-51.9%"],
            ],
            "avg-order-value": [
                ["Customer", "Orders", "Average order", "Year before", "Change"],
                ["Alfreds", "1", "$360.00", "$168.61", "+113.5%"],
                ["Berglunds", "1", "$81.03", "-", "-"],
            ],
        }
        for page, table in tables.items():
            with self.subTest(page=page):
                response = self.client.get(f"/statistics/{page}/", YEAR_1998)
                self.assertEqual(read_table(response), table)
                self.assertIn(
                    "Orders from 1 January 1998 to 2 March 1998, next to the same days one year "
                    "earlier. The year before only has orders from 10 January 1997 on.",
                    read_text(response),
                )

    def test_the_page_names_the_periods_around_a_pause(self):
        create_line(create_order(order_date=date(2026, 12, 26)), create_product(), quantity=1)
        response = self.client.get("/statistics/employee-sales/", {"start": "1998-01-10"})
        self.assertIn(
            "Orders from 10 January 1998 to 2 March 1998 and on 26 December 2026, next to the same "
            "days one year earlier.",
            read_text(response),
        )
        self.assertNotIn("The year before only has orders", read_text(response))

    def test_a_year_without_orders_before_it_is_not_compared(self):
        response = self.client.get(
            "/statistics/employee-sales/", {"start": "1997-01-01", "end": "1997-12-31"}
        )
        self.assertEqual(
            read_table(response),
            [
                ["Employee", "Orders", "Revenue"],
                ["Nancy Davolio", "1", "$168.61"],
                ["Andrew Fuller", "1", "$60.85"],
            ],
        )

    def test_names_lead_to_their_own_page(self):
        pages = {
            "employee-sales/": "/employees/2/",
            "sales-by-category/": "/categories/1/",
            "vendor-revenue/": "/suppliers/1/",
            "top-products/": "/products/1/",
            "avg-order-value/": "/customers/ALFKI/",
            "discounts/": "/employees/1/",
            "discounts/?group=customer": "/customers/BERGS/",
            "discounts/?group=category": "/categories/2/",
            "discounts/?group=product": "/products/2/",
        }
        for page, address in pages.items():
            with self.subTest(page=page):
                self.assertIn(address, read_links(self.client.get(f"/statistics/{page}")))

    def test_key_figures(self):
        pages = {
            "employee-sales": {"Revenue": "$670.49", "Orders": "4", "Average order": "$167.62"},
            "discounts": {
                "Cost of discounts": "$18.07",
                "Part of the full price": "2.6%",
                "Order lines with a discount": "50.0%",
            },
            "delivery-times": {
                "Shipped": "3", "Shipped late": "1", "Still open": "1", "Freight": "$35.75",
            },
            "inventory": {
                "Stock value": "$985.25",
                "In discontinued products": "$46.50",
                "Products to reorder": "1",
                "Products on order": "1",
            },
        }
        for page, figures in pages.items():
            with self.subTest(page=page):
                self.assertEqual(_figures(self.client.get(f"/statistics/{page}/")), figures)

    def test_the_browser_sorts_by_the_value_behind_the_text(self):
        page = self.client.get("/statistics/monthly-sales/").content.decode()
        self.assertIn('data-order="1998-01-01"', page)
        # SQLite adds zeros
        self.assertRegex(page, r'data-order="168\.610*"')

    def test_a_late_shipper_leads_to_its_late_orders(self):
        links = read_links(self.client.get("/statistics/delivery-times/"))
        self.assertIn("/orders/?status=shipped_late&shipper=2", links)
        self.assertNotIn("/orders/?status=shipped_late&shipper=1", links)

    def test_without_late_orders_there_is_no_heading_for_them(self):
        pages = {"Sweden": True, "Germany": False}
        for country, has_late_orders in pages.items():
            with self.subTest(country=country):
                response = self.client.get("/statistics/delivery-times/", {"country": country})
                self.assertEqual("Late orders" in response.content.decode(), has_late_orders)


class ReportFilterTest(ReportTestCase):
    def test_filters_work_together(self):
        response = self.client.get(
            "/statistics/top-products/", {"country": "Sweden", "category": "2"}
        )
        self.assertEqual(
            read_table(response),
            [
                ["Product", "Units sold", "Revenue"],
                ["Gumbo Mix", "4", "$82.20"],
                ["Aniseed Syrup", "7", "$59.68"],
            ],
        )

    def test_the_inventory_of_one_category(self):
        response = self.client.get("/statistics/inventory/", {"category": "2"})
        self.assertEqual([row[0] for row in read_table(response)], ["Product", "Aniseed Syrup", "Gumbo Mix"])
        self.assertEqual(_figures(response)["Stock value"], "$236.75")

    def test_a_filter_with_a_mistake_is_explained(self):
        mistakes = [
            ({"start": "1998-12-31", "end": "1998-01-01"}, "The period ends before it starts."),
            ({"start": "31.12.1998"}, "Enter a valid date."),
            ({"category": "99"}, "Select a valid choice."),
            ({"country": "Atlantis"}, "Select a valid choice."),
        ]
        for query, explanation in mistakes:
            with self.subTest(query=query):
                response = self.client.get("/statistics/employee-sales/", query)
                self.assertContains(response, explanation, status_code=400)
                self.assertNotContains(response, "Download as CSV", status_code=400)

    def test_the_inventory_page_explains_a_mistake_too(self):
        response = self.client.get("/statistics/inventory/", {"category": "99"})
        self.assertContains(response, "Select a valid choice.", status_code=400)

    def test_a_filter_that_nothing_matches(self):
        response = self.client.get("/statistics/employee-sales/", {"country": "France"})
        self.assertContains(response, "Nothing matches this filter.")

    def test_the_buttons_for_whole_years_keep_the_other_filters(self):
        links = read_links(self.client.get("/statistics/employee-sales/", {"country": "Germany"}))
        self.assertIn("?country=Germany&start=1997-01-01&end=1997-12-31", links)
        self.assertIn("?country=Germany&start=1998-01-01&end=1998-12-31", links)


class ReportCsvTest(ReportTestCase):
    def test_the_file_has_the_same_rows_with_plain_numbers(self):
        response = self.client.get("/statistics/employee-sales/", {**YEAR_1998, "format": "csv"})
        self.assertEqual(response["Content-Type"], "text/csv; charset=utf-8")
        self.assertEqual(
            response["Content-Disposition"], 'attachment; filename="employee-sales.csv"'
        )
        self.assertTrue(response.content.startswith(b"\xef\xbb\xbf"))
        self.assertEqual(
            _read_csv(response),
            [
                ["Employee", "Orders", "Revenue", "Year before", "Change"],
                ["Andrew Fuller", "1", "360.00", "0.00", ""],
                ["Nancy Davolio", "1", "81.03", "168.61", "-51.94"],
            ],
        )

    def test_months_and_statuses_are_written_out(self):
        months = _read_csv(self.client.get("/statistics/monthly-sales/", {"format": "csv"}))
        self.assertEqual(months[1], ["1997-01-01", "1", "13", "168.61", "", ""])
        stock = _read_csv(self.client.get("/statistics/inventory/", {"format": "csv"}))
        self.assertEqual(stock[1][:3], ["Chai", "In stock", "39"])

    def test_half_a_cent_goes_up_like_on_the_page(self):
        create_order(ship_via=Shipper.objects.get(pk=2), freight=Decimal("5.25"))
        page = read_table(self.client.get("/statistics/delivery-times/"))
        self.assertEqual([row[-1] for row in page], ["Average freight", "$10.25", "$5.13"])
        file = _read_csv(self.client.get("/statistics/delivery-times/", {"format": "csv"}))
        self.assertEqual([row[-1] for row in file], ["Average freight", "10.25", "5.13"])

    def test_a_spreadsheet_does_not_run_a_name_as_a_formula(self):
        Customer.objects.filter(pk="ALFKI").update(company_name='=HYPERLINK("http://example.com")')
        rows = _read_csv(self.client.get("/statistics/avg-order-value/", {"format": "csv"}))
        self.assertEqual(rows[1][0], "'=HYPERLINK(\"http://example.com\")")

    def test_the_button_keeps_the_filter(self):
        response = self.client.get("/statistics/employee-sales/", {"country": "Germany"})
        self.assertIn("?country=Germany&format=csv", read_links(response))


class ReportChartTest(ReportTestCase):
    def test_the_chart_shows_the_rows_of_the_table(self):
        chart = self.client.get("/statistics/employee-sales/").context["chart"]
        self.assertEqual(chart["title"], "Revenue per employee")
        self.assertEqual(chart["names"], ["Andrew Fuller", "Nancy Davolio"])
        self.assertEqual(chart["series"], [{"name": "Revenue", "values": [420.85, 249.64]}])

    def test_a_period_adds_a_series_for_the_year_before(self):
        chart = self.client.get("/statistics/employee-sales/", YEAR_1998).context["chart"]
        self.assertEqual(
            chart["series"],
            [
                {"name": "Revenue", "values": [360.0, 81.03]},
                {"name": "Year before", "values": [0.0, 168.61]},
            ],
        )

    def test_the_line_stops_where_months_are_missing(self):
        create_line(create_order(order_date=date(1997, 12, 31)), create_product(), quantity=1)
        chart = self.client.get("/statistics/monthly-sales/").context["chart"]
        self.assertTrue(chart["isLine"])
        self.assertEqual(
            chart["names"],
            ["January 1997", "-", "March 1997", "-", "December 1997", "January 1998", "-", "March 1998"],
        )
        revenue, year_before = (series["values"] for series in chart["series"])
        self.assertEqual(revenue, [168.61, None, 60.85, None, 19.99, 360.0, None, 81.03])
        self.assertEqual(year_before, [None, None, None, None, None, 168.61, None, 0.0])

    def test_the_stock_value_is_added_up_per_category(self):
        chart = self.client.get("/statistics/inventory/").context["chart"]
        self.assertEqual(chart["names"], ["Beverages", "Condiments", "Produce"])
        self.assertEqual(chart["series"][0]["values"], [702.0, 236.75, 46.5])

    def test_a_long_list_is_cut_and_the_chart_says_so(self):
        order = create_order()
        for number in range(TOP_PRODUCTS):
            create_line(order, create_product(product_name=f"Product {number}"), quantity=1)
        response = self.client.get("/statistics/top-products/")
        rows = read_table(response)[1:]
        self.assertEqual(len(rows), TOP_PRODUCTS)
        self.assertEqual([row[0] for row in rows[:3]], ["Chai", "Aniseed Syrup", "Gumbo Mix"])
        chart = response.context["chart"]
        self.assertEqual(chart["title"], "Revenue per product, top 15 of 20")
        self.assertEqual(chart["names"], [row[0] for row in rows[:MAX_BARS]])

    def test_a_name_cannot_break_out_of_the_page(self):
        customer = create_customer(company_name="</script><script>alert(1)</script>")
        create_line(create_order(customer=customer), create_product(), quantity=100)
        response = self.client.get("/statistics/avg-order-value/")
        self.assertNotContains(response, "<script>alert(1)")


class PurchasesTest(ReportTestCase):
    def test_a_purchase_brings_the_stock_to_twice_the_reorder_level(self):
        response = self.client.get("/statistics/inventory/")
        self.assertContains(response, "Cajun Delights")
        self.assertEqual(self._purchases(response), {"Cajun Delights": [("Gumbo Mix", 5)]})

    def test_units_on_their_way_are_counted_and_at_least_one_is_bought(self):
        create_product(product_name="Almost there", units_in_stock=3, units_on_order=4, reorder_level=8)
        create_product(product_name="No level", units_in_stock=0, units_on_order=0, reorder_level=0)
        create_product(product_name="No supplier", supplier=None, units_in_stock=0, units_on_order=None, reorder_level=2)
        response = self.client.get("/statistics/inventory/")
        self.assertEqual(
            self._purchases(response),
            {
                "Exotic Liquids": [("Almost there", 9), ("No level", 1)],
                "Cajun Delights": [("Gumbo Mix", 5)],
                "None": [("No supplier", 4)],
            },
        )

    def test_nothing_to_buy(self):
        response = self.client.get("/statistics/inventory/", {"category": "1"})
        self.assertContains(response, "Every product has enough in stock or on order.")

    @staticmethod
    def _purchases(response: HttpResponse) -> dict[str, list[tuple[str, int]]]:
        return {
            str(supplier): [(purchase.product.product_name, purchase.quantity) for purchase in products]
            for supplier, products in response.context["purchases"].items()
        }


class DashboardTest(ReportTestCase):
    def test_the_dashboard_sums_up_the_business(self):
        response = self.client.get("/statistics/")
        self.assertEqual(
            _figures(response),
            {"Revenue": "$670.49", "Orders": "4", "Open orders": "1", "Stock value": "$985.25"},
        )
        charts = [chart["title"] for _, chart in response.context["charts"]]
        self.assertEqual(charts, ["Revenue per month", "Revenue per category"])

    def test_the_dashboard_and_the_menu_lead_to_every_report(self):
        addresses = {reverse(report.url_name) for report in REPORTS}
        for page in ("/statistics/", "/"):
            with self.subTest(page=page):
                self.assertLessEqual(addresses, set(read_links(self.client.get(page))))


class EmptyReportsTest(TestCase):
    def test_every_report_opens_without_any_data(self):
        self.client.force_login(create_user())
        for report in REPORTS:
            with self.subTest(report=report.title):
                response = self.client.get(reverse(report.url_name))
                self.assertContains(response, "Nothing matches this filter.")
        self.assertContains(self.client.get("/statistics/"), "Statistics dashboard")

    def test_a_product_without_a_price_or_category_is_in_the_inventory(self):
        self.client.force_login(create_user())
        create_product(unit_price=None, supplier=None, category=None, units_in_stock=None)
        self.assertEqual(
            read_table(self.client.get("/statistics/inventory/"))[1],
            ["Test Product", "Reorder", "0", "10", "20", "-", "$0.00", "-", "-"],
        )
