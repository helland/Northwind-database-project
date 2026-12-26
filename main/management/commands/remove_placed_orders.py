"""Take the database back to Northwind's own orders."""

from typing import Any

from django.core.management.base import BaseCommand, CommandParser

from main.models import PlacedOrder
from main.services.orders import remove_placed_orders


class Command(BaseCommand):
    help = "Removes every order that was placed on this site and puts the products back in stock."

    def add_arguments(self, parser: CommandParser) -> None:
        parser.add_argument("--no-input", action="store_true", help="Don't ask for confirmation.")

    def handle(self, *args: Any, **options: Any) -> None:
        number = PlacedOrder.objects.count()
        if not number:
            self.stdout.write("There are no placed orders.")
            return
        if not options["no_input"]:
            answer = input(f"Remove {number} placed orders? Type yes to go on: ")
            if answer != "yes":
                self.stdout.write("Nothing was removed.")
                return
        self.stdout.write(self.style.SUCCESS(f"Removed {remove_placed_orders()} placed orders."))
