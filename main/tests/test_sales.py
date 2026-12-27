"""Tests for the sales statistics. ``create_sales`` lists the orders behind the numbers."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal
from itertools import product as combinations
from unittest import skipUnless

from django.db import connection
from django.test import SimpleTestCase, TestCase

from ..models import OrderDetail, Product
from ..services import sales
from ..services.amounts import line_total
from ..services.orders import get_all_orders
from ..services.sales import LONGEST_PAUSE, DiscountGroup, Period, SalesFilter, compare
from .factories import (
    create_category,
    create_line,
    create_order,
    create_product,
    create_sales,
)

BEVERAGES = 1


def _year_1998() -> SalesFilter:
    return SalesFilter(start=date(1998, 1, 1), end=date(1998, 12, 31))


def _pick(rows: list[sales.Row], *keys: str) -> list[tuple]:
    return [tuple(row[key] for key in keys) for row in rows]


class PeriodTest(SimpleTestCase):
    def test_the_year_before_a_leap_day_ends_on_28_february(self):
        period = Period(date(1996, 2, 29), date(1997, 2, 28))
        self.assertEqual(period.year_before(), Period(date(1995, 2, 28), date(1996, 2, 28)))


class CompareTest(SimpleTestCase):
    def test_the_first_order_decides_what_there_is_to_compare_with(self):
        cases = [
            # first order, first order of the year before, is complete
            (date(1997, 1, 10), date(1997, 1, 10), True),
            (date(1997, 1, 11), date(1997, 1, 11), False),
            (date(1997, 3, 5), date(1997, 3, 5), False),
            (date(1997, 3, 6), None, False),
        ]
        for first_order, first_order_before, is_complete in cases:
            order_days = [first_order, date(1997, 12, 1), date(1998, 3, 5)]
            comparison = compare(order_days, start=date(1998, 1, 10))
            with self.subTest(first_order=first_order):
                self.assertEqual(comparison.first_order_before, first_order_before)
                self.assertEqual(comparison.is_complete, is_complete)

    def test_only_a_pause_of_more_than_a_year_splits_the_period(self):
        last_order = date(1998, 5, 6)
        one_period = compare([last_order, last_order + LONGEST_PAUSE])
        self.assertEqual(one_period.periods, (Period(last_order, last_order + LONGEST_PAUSE),))
        next_order = last_order + LONGEST_PAUSE + timedelta(days=1)
        two_periods = compare([last_order, next_order])
        self.assertEqual(
            two_periods.periods, (Period(last_order, last_order), Period(next_order, next_order))
        )

    def test_a_period_only_ends_early_when_the_orders_do(self):
        order_days = [date(1997, 12, 30), date(1998, 1, 30), date(1998, 2, 2)]
        periods = [
            # the chosen last day, the last day to compare
            (date(1998, 1, 31), date(1998, 1, 31)),
            (date(1998, 2, 1), date(1998, 2, 1)),
            (date(1998, 2, 28), date(1998, 2, 2)),
            (None, date(1998, 2, 2)),
        ]
        for chosen, end in periods:
            with self.subTest(chosen=chosen):
                comparison = compare(order_days, start=date(1998, 1, 1), end=chosen)
                self.assertEqual(comparison.periods, (Period(date(1998, 1, 1), end),))
                self.assertEqual(comparison.before, (Period(date(1997, 1, 1), end.replace(year=1997)),))

    def test_the_years_of_a_pause_are_not_compared(self):
        order_days = [date(1997, 5, 1), date(1997, 5, 20), date(1998, 5, 6), date(2026, 12, 26)]
        comparison = compare(order_days, start=date(1998, 1, 1))
        self.assertEqual(
            comparison.periods,
            (
                Period(date(1998, 1, 1), date(1998, 5, 6)),
                Period(date(2026, 12, 26), date(2026, 12, 26)),
            ),
        )
        self.assertEqual(
            comparison.before,
            (
                Period(date(1997, 1, 1), date(1997, 5, 6)),
                Period(date(2025, 12, 26), date(2025, 12, 26)),
            ),
        )

    def test_a_period_that_starts_in_a_pause(self):
        comparison = compare([date(1998, 5, 6), date(2026, 12, 26)], start=date(2000, 1, 1))
        self.assertEqual(
            comparison.periods, (Period(date(2026, 12, 26), date(2026, 12, 26)),)
        )
        self.assertIsNone(comparison.first_order_before)


class ComparisonTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        create_sales()

    def test_the_period_stops_at_its_last_order(self):
        comparison = _year_1998().comparison
        self.assertEqual(comparison.periods, (Period(date(1998, 1, 1), date(1998, 3, 2)),))
        self.assertEqual(comparison.before, (Period(date(1997, 1, 1), date(1997, 3, 2)),))

    def test_the_period_starts_at_the_first_order(self):
        comparison = SalesFilter(start=date(1990, 1, 1), end=date(1997, 12, 31)).comparison
        self.assertEqual(comparison.periods, (Period(date(1997, 1, 10), date(1997, 12, 31)),))
        self.assertIsNone(comparison.first_order_before)

    def test_a_period_without_orders_has_nothing_to_compare(self):
        after_the_last_order = SalesFilter(start=date(1998, 3, 3))
        self.assertIsNone(after_the_last_order.comparison)
        self.assertIsNone(SalesFilter(end=date(1996, 12, 31)).comparison)
        self.assertEqual(sales.by_employee(after_the_last_order), [])
        self.assertEqual(sales.by_month(after_the_last_order), [])
        self.assertEqual(sales.totals(after_the_last_order)["orders"], 0)

    def test_the_years_are_those_with_orders(self):
        self.assertEqual(
            sales.get_years(),
            [
                Period(date(1997, 1, 1), date(1997, 12, 31)),
                Period(date(1998, 1, 1), date(1998, 12, 31)),
            ],
        )


class SalesTest(TestCase):
    @classmethod
    def setUpTestData(cls):
        create_sales()

    def test_the_total_adds_up_order_lines_in_whole_cents(self):
        self.assertEqual(
            sales.totals(SalesFilter()),
            {"orders": 4, "units": 44, "revenue": Decimal("670.49"), "change": None},
        )

    def test_the_total_of_a_period_comes_with_the_same_days_a_year_earlier(self):
        totals = sales.totals(_year_1998())
        self.assertEqual((totals["orders"], totals["units"]), (2, 28))
        self.assertEqual(totals["revenue"], Decimal("441.03"))
        self.assertEqual((totals["orders_before"], totals["units_before"]), (1, 13))
        self.assertEqual(totals["revenue_before"], Decimal("168.61"))
        self.assertAlmostEqual(totals["change"], Decimal("161.57"), places=2)

    def test_the_order_pages_and_the_statistics_agree(self):
        self.assertEqual(
            sum(order.value for order in get_all_orders()), sales.totals(SalesFilter())["revenue"]
        )

    def test_totals_for_one_customer(self):
        self.assertEqual(
            sales.totals_for(order__customer="ALFKI"),
            {"orders": 2, "units": 33, "revenue": Decimal("528.61")},
        )

    def test_employees_from_the_highest_revenue_down(self):
        self.assertEqual(
            _pick(sales.by_employee(SalesFilter()), "employee_id", "employee", "orders", "revenue"),
            [
                (2, "Andrew Fuller", 2, Decimal("420.85")),
                (1, "Nancy Davolio", 2, Decimal("249.64")),
            ],
        )

    def test_an_employee_with_sales_in_only_one_of_the_years(self):
        self.assertEqual(
            _pick(sales.by_employee(_year_1998()), "employee", "revenue", "revenue_before"),
            [
                ("Andrew Fuller", Decimal("360.00"), 0),
                ("Nancy Davolio", Decimal("81.03"), Decimal("168.61")),
            ],
        )
        andrew, nancy = sales.by_employee(_year_1998())
        self.assertIsNone(andrew["change"])
        self.assertAlmostEqual(nancy["change"], Decimal("-51.94"), places=2)

    def test_a_category_that_was_never_sold_has_no_row(self):
        self.assertEqual(
            _pick(sales.by_category(SalesFilter()), "category", "orders", "units", "revenue"),
            [
                ("Beverages", 2, 30, Decimal("504.00")),
                ("Condiments", 3, 14, Decimal("166.49")),
            ],
        )

    def test_suppliers(self):
        self.assertEqual(
            _pick(sales.by_supplier(SalesFilter()), "supplier_id", "supplier", "units", "revenue"),
            [
                (1, "Exotic Liquids", 40, Decimal("588.29")),
                (2, "Cajun Delights", 4, Decimal("82.20")),
            ],
        )

    def test_the_best_selling_products(self):
        everything = [
            (1, "Chai", 30, Decimal("504.00")),
            (2, "Aniseed Syrup", 10, Decimal("84.29")),
            (3, "Gumbo Mix", 4, Decimal("82.20")),
        ]
        keys = ("product_id", "product_name", "units", "revenue")
        self.assertEqual(_pick(sales.by_product(SalesFilter()), *keys), everything)
        self.assertEqual(_pick(sales.by_product(SalesFilter(), limit=2), *keys), everything[:2])

    def test_countries(self):
        self.assertEqual(
            _pick(sales.by_country(SalesFilter()), "country", "orders", "revenue"),
            [("Germany", 2, Decimal("528.61")), ("Sweden", 2, Decimal("141.88"))],
        )

    def test_months_stand_next_to_the_same_month_a_year_earlier(self):
        self.assertEqual(
            _pick(sales.by_month(SalesFilter()), "month", "orders", "revenue", "revenue_before"),
            [
                (date(1997, 1, 1), 1, Decimal("168.61"), None),
                (date(1997, 3, 1), 1, Decimal("60.85"), None),
                (date(1998, 1, 1), 1, Decimal("360.00"), Decimal("168.61")),
                # The last order is from 2 March, and the one in March 1997 is from the 5th
                (date(1998, 3, 1), 1, Decimal("81.03"), 0),
            ],
        )

    def test_a_month_on_its_own_has_the_same_figures_as_in_the_table(self):
        last_of_january = create_order(customer_id="ALFKI", order_date=date(1997, 1, 31))
        create_line(last_of_january, create_product(), unit_price=Decimal("10.00"), quantity=1)
        january = SalesFilter(start=date(1998, 1, 1), end=date(1998, 1, 31))
        in_the_table = [row for row in sales.by_month(SalesFilter()) if row["month"] == january.start]
        for rows in (in_the_table, sales.by_month(january), [sales.totals(january)]):
            self.assertEqual(
                _pick(rows, "orders", "revenue", "revenue_before"),
                [(1, Decimal("360.00"), Decimal("178.61"))],
            )

    def test_an_order_placed_years_later_leaves_the_comparison_as_it_was(self):
        new_order = create_order(customer_id="ALFKI", order_date=date(2026, 12, 26))
        create_line(new_order, create_product(), quantity=1)
        self.assertEqual(
            _pick(sales.by_month(SalesFilter())[-2:], "month", "revenue_before"),
            [(date(1998, 3, 1), 0), (date(2026, 12, 1), None)],
        )
        since_1998 = sales.totals(SalesFilter(start=date(1998, 1, 1)))
        self.assertEqual((since_1998["orders"], since_1998["orders_before"]), (3, 1))
        self.assertEqual(since_1998["revenue_before"], Decimal("168.61"))

    def test_a_month_in_which_only_others_bought_has_zeros(self):
        self.assertEqual(
            _pick(sales.by_month(SalesFilter(country="Germany")), "month", "orders", "revenue"),
            [
                (date(1997, 1, 1), 1, Decimal("168.61")),
                (date(1997, 3, 1), 0, 0),
                (date(1998, 1, 1), 1, Decimal("360.00")),
                (date(1998, 3, 1), 0, 0),
            ],
        )

    def test_the_average_order_of_each_customer(self):
        self.assertEqual(
            _pick(sales.average_order_value(SalesFilter()), "customer_id", "orders", "average"),
            [("ALFKI", 2, Decimal("264.31")), ("BERGS", 2, Decimal("70.94"))],
        )

    def test_a_customer_who_only_bought_the_year_before_has_no_average(self):
        order = create_order(customer_id="PARIS", order_date=date(1997, 1, 15))
        create_line(order, Product.objects.get(pk=1))
        alfreds, berglunds = sales.average_order_value(_year_1998())
        self.assertEqual((alfreds["customer"], berglunds["customer"]), ("Alfreds", "Berglunds"))
        self.assertEqual(alfreds["average_before"], Decimal("168.61"))
        self.assertNotIn("average_before", berglunds)

    def test_filters_narrow_the_order_lines_down(self):
        cases = [
            (SalesFilter(country="Germany"), Decimal("528.61")),
            (SalesFilter(category_id=BEVERAGES), Decimal("504.00")),
            (SalesFilter(country="Sweden", category_id=BEVERAGES), 0),
            (SalesFilter(start=date(1997, 3, 5), end=date(1998, 1, 20)), Decimal("420.85")),
            (SalesFilter(start=date(1998, 1, 21)), Decimal("81.03")),
            (SalesFilter(end=date(1997, 3, 4)), Decimal("168.61")),
        ]
        for sales_filter, revenue in cases:
            with self.subTest(sales_filter=sales_filter):
                self.assertEqual(sales.totals(sales_filter)["revenue"], revenue)

    def test_what_discounts_cost(self):
        nancy, andrew = sales.discounts(SalesFilter(), DiscountGroup.EMPLOYEE)
        self.assertEqual((nancy["group_id"], nancy["name"]), (1, "Nancy Davolio"))
        self.assertEqual((nancy["lines"], nancy["discounted_lines"], nancy["share"]), (4, 2, 50))
        self.assertEqual((nancy["full_price"], nancy["cost"]), (Decimal("264.51"), Decimal("14.87")))
        self.assertAlmostEqual(nancy["average_discount"], Decimal("5.62"), places=2)
        self.assertEqual((andrew["name"], andrew["cost"]), ("Andrew Fuller", Decimal("3.20")))

    def test_discounts_split_in_other_ways(self):
        cases = [
            (DiscountGroup.CUSTOMER, [("BERGS", "Berglunds", "13.73"), ("ALFKI", "Alfreds", "4.34")]),
            (DiscountGroup.CATEGORY, [(2, "Condiments", "18.07"), (1, "Beverages", "0.00")]),
            (
                DiscountGroup.PRODUCT,
                [(2, "Aniseed Syrup", "14.87"), (3, "Gumbo Mix", "3.20"), (1, "Chai", "0.00")],
            ),
        ]
        for group, expected in cases:
            with self.subTest(group=group):
                self.assertEqual(
                    _pick(sales.discounts(SalesFilter(), group), "group_id", "name", "cost"),
                    [(group_id, name, Decimal(cost)) for group_id, name, cost in expected],
                )

    def test_deliveries_leave_open_orders_out_of_the_averages(self):
        speedy, united = sales.deliveries(SalesFilter())
        self.assertEqual(
            speedy,
            {
                "shipper_id": 1, "shipper": "Speedy Express", "shipped": 2, "still_open": 1,
                "late": 0, "late_share": 0, "average_days": 3,
                "total_freight": Decimal("30.75"), "average_freight": Decimal("10.25"),
            },
        )
        self.assertEqual(
            united,
            {
                "shipper_id": 2, "shipper": "United Package", "shipped": 1, "still_open": 0,
                "late": 1, "late_share": 100, "average_days": 36,
                "total_freight": Decimal("5.00"), "average_freight": Decimal("5.00"),
            },
        )

    def test_discounts_and_deliveries_count_the_first_and_last_day_of_a_period(self):
        second_and_third_order = SalesFilter(start=date(1997, 3, 5), end=date(1998, 1, 20))
        self.assertEqual(
            _pick(sales.discounts(second_and_third_order, DiscountGroup.EMPLOYEE), "name", "lines"),
            [("Andrew Fuller", 2)],
        )
        self.assertEqual(
            _pick(sales.deliveries(second_and_third_order), "shipper", "shipped"),
            [("Speedy Express", 1), ("United Package", 1)],
        )

    def test_a_shipper_with_only_open_orders_comes_last(self):
        march = SalesFilter(start=date(1998, 3, 1))
        (speedy,) = sales.deliveries(march)
        self.assertEqual((speedy["still_open"], speedy["average_days"]), (1, None))
        self.assertIsNone(speedy["late_share"])


class EmptyDatabaseTest(TestCase):
    def test_statistics_without_any_orders(self):
        self.assertEqual(
            sales.totals(SalesFilter()), {"orders": 0, "units": 0, "revenue": 0, "change": None}
        )
        self.assertEqual(sales.by_month(SalesFilter()), [])
        self.assertEqual(sales.get_years(), [])
        self.assertEqual(sales.deliveries(SalesFilter()), [])


class MissingLinksTest(TestCase):
    def test_sales_without_a_supplier_customer_and_employee_still_count(self):
        product = create_product(supplier=None, category=create_category(), unit_price=Decimal(5))
        order = create_order(customer=None, employee=None, ship_via=None)
        create_line(order, product, quantity=2)

        for report in (sales.by_supplier, sales.by_employee, sales.by_country):
            with self.subTest(report=report.__name__):
                self.assertEqual(_pick(report(SalesFilter()), "revenue"), [(10,)])


@skipUnless(connection.vendor == "postgresql", "SQLite calculates with floats")
class RoundingTest(TestCase):
    def test_sql_and_python_round_every_line_alike(self):
        prices = ("0.01", "2.50", "4.45", "9.65", "14.50", "21.35", "43.90", "263.50")
        discounts = (0, 0.03, 0.05, 0.1, 0.15, 0.2, 0.25)
        quantities = (1, 3, 7, 130)
        for unit_price, discount, quantity in combinations(prices, discounts, quantities):
            create_line(
                create_order(),
                create_product(unit_price=Decimal(unit_price)),
                discount=discount,
                quantity=quantity,
            )
        lines = OrderDetail.objects.annotate(sql_total=line_total())
        self.assertEqual(lines.count(), len(prices) * len(discounts) * len(quantities))
        self.assertEqual(
            [line.pk for line in lines if line.sql_total != line.line_total], []
        )
