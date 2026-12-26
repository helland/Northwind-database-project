"""Tests for the pages of customers, employees and the organisation."""

from __future__ import annotations

from datetime import date

from django.test import TestCase

from ..models import CustomerDemographic, EmployeeTerritory, Region, Territory
from .factories import create_employee, create_sales, create_user
from .page_reader import read_table


class PeopleTestCase(TestCase):
    """Signed in, with the customers and employees of ``create_sales``."""

    @classmethod
    def setUpTestData(cls):
        create_sales()
        cls.user = create_user()

    def setUp(self):
        self.client.force_login(self.user)


class CustomerPagesTest(PeopleTestCase):
    def test_the_list_of_customers(self):
        rows = read_table(self.client.get("/customers/"))
        self.assertEqual(
            [row[:2] for row in rows],
            [["ID", "Company"], ["ALFKI", "Alfreds"], ["BERGS", "Berglunds"], ["PARIS", "Paris"]],
        )

    def test_a_customer_with_their_orders(self):
        response = self.client.get("/customers/ALFKI/")
        self.assertEqual(
            [(figure.label, figure.value) for figure in response.context["figures"]],
            [("Revenue", "$528.61"), ("Orders", "2"), ("Average order", "$264.31")],
        )
        rows = read_table(response)
        self.assertEqual([row[0] for row in rows], ["Order", "3", "1"])
        self.assertNotIn("Customer", rows[0])

    def test_a_customer_without_orders(self):
        response = self.client.get("/customers/PARIS/")
        self.assertContains(response, "This customer hasn't ordered anything yet.")
        self.assertContains(response, "$0.00")

    def test_a_customer_that_does_not_exist(self):
        self.assertEqual(self.client.get("/customers/NOONE/").status_code, 404)

    def test_the_customer_types(self):
        CustomerDemographic.objects.create(customer_type_id="CORP", customer_desc="Corporate")
        self.assertContains(self.client.get("/demographics/"), "Corporate")


class EmployeePagesTest(PeopleTestCase):
    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.boss = create_employee(
            first_name="Steven", last_name="Buchanan", hire_date=date(1993, 10, 17),
            address="14 Garrett Hill\\nFlat 2", notes="Speaks French.",
        )
        cls.member = create_employee(first_name="Anne", last_name="Dodsworth", reports_to=cls.boss)
        eastern = Region.objects.create(region_id=1, region_description="Eastern")
        for territory_id, name in (("01581", "Westboro"), ("01730", "Bedford")):
            Territory.objects.create(
                territory_id=territory_id, territory_description=name, region=eastern
            )
        EmployeeTerritory.objects.create(employee=cls.boss, territory_id="01581")

    def test_the_list_of_employees(self):
        self.assertEqual(
            read_table(self.client.get("/employees/")),
            [
                ["ID", "Name", "Title", "Hired", "City", "Country", "Phone", "Reports to"],
                ["3", "Steven Buchanan", "Sales Rep", "1993-10-17", "-", "-", "-", "-"],
                ["1", "Nancy Davolio", "Sales Rep", "-", "-", "-", "-", "-"],
                ["4", "Anne Dodsworth", "Sales Rep", "-", "-", "-", "-", "Steven Buchanan"],
                ["2", "Andrew Fuller", "Sales Rep", "-", "-", "-", "-", "-"],
            ],
        )

    def test_an_employee_with_their_manager_team_and_territories(self):
        response = self.client.get(f"/employees/{self.boss.pk}/")
        self.assertContains(response, "17 Oct 1993")
        self.assertContains(response, "14 Garrett Hill<br>Flat 2")
        self.assertContains(response, "Speaks French.")
        self.assertContains(response, "Anne Dodsworth")
        self.assertContains(response, "Westboro")
        self.assertNotContains(response, "Bedford")
        self.assertContains(response, "handled any orders yet.")
        self.assertContains(self.client.get(f"/employees/{self.member.pk}/"), "Steven Buchanan")

    def test_an_employee_with_their_orders(self):
        rows = read_table(self.client.get("/employees/1/"))
        self.assertEqual([row[0] for row in rows], ["Order", "4", "1"])
        self.assertNotIn("Employee", rows[0])

    def test_the_organisation_chart_puts_a_team_under_its_manager(self):
        response = self.client.get("/organisation/")
        self.assertEqual(
            [
                (branch.employee.last_name, [report.employee.last_name for report in branch.reports])
                for branch in response.context["organisation"]
            ],
            [("Buchanan", ["Dodsworth"]), ("Davolio", []), ("Fuller", [])],
        )
        self.assertContains(response, "Anne Dodsworth")
        self.assertEqual(
            read_table(response),
            [
                ["Region", "Territory", "Postal code", "Employee"],
                ["Eastern", "Bedford", "01730", "Nobody"],
                ["Eastern", "Westboro", "01581", "Steven Buchanan"],
            ],
        )
