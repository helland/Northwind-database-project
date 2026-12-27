"""Take the database back to Northwind as it came."""

from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from main.models import Origin, PlacedOrder
from portal.models import Quote
from simulation.services.restore import restore
from stock.models import Purchase


class Command(BaseCommand):
    help = "Removes what people and the simulator did in Northwind and moves its dates back."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--no-input", action="store_true", help="Don't ask for confirmation.")

    def handle(self, *args: Any, **options: Any) -> None:
        if not options["no_input"] and not self._ask():
            self.stdout.write("Nothing was removed.")
            return
        restore()
        self.stdout.write(self.style.SUCCESS("Northwind is as it came."))

    def _ask(self) -> bool:
        orders = PlacedOrder.objects.count()
        purchases = Purchase.objects.exclude(origin=Origin.NORTHWIND).count()
        quotes = Quote.objects.count()
        self.stdout.write(
            f"This removes the {orders} orders, {purchases} purchases and {quotes} quotes of people "
            "and the simulator, and undoes every change in the stock. Accounts, access to the portal "
            "and product lists stay."
        )
        return input("Type yes to go on: ") == "yes"
