"""Bring Northwind from the nineties to today."""

from typing import Any

from django.core.management.base import BaseCommand, CommandError

from simulation.models import Simulation
from simulation.services import days


class Command(BaseCommand):
    help = "Moves Northwind's dates close to today and simulates its business from there on."

    def handle(self, *args: Any, **options: Any) -> None:
        simulation = Simulation.objects.first() or self._start()
        if simulation.is_paused:
            raise CommandError("The simulator is paused. An administrator can turn it on again.")
        self.stdout.write("Simulating the days until today ...")
        self.stdout.write(self.style.SUCCESS(f"Simulated {days.catch_up()} days."))

    def _start(self) -> Simulation:
        try:
            simulation = days.start()
        except days.NoOrders:
            raise CommandError("There are no orders of Northwind to go by.") from None
        self.stdout.write(
            f"Northwind's dates moved {simulation.years_moved} years. "
            f"Its own last order is of {simulation.started_on}."
        )
        return simulation
