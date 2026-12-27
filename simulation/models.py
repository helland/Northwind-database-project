"""The state of the simulator."""

from __future__ import annotations

from django.db import models
from django.db.models import Q
from django.utils import timezone


class Simulation(models.Model):
    """How far the simulator is. There is one row, or none while Northwind is in the nineties."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    years_moved = models.PositiveSmallIntegerField(
        help_text="How far Northwind's own dates were moved."
    )
    started_on = models.DateField(help_text="The day of Northwind's own last order.")
    simulated_until = models.DateField()
    is_paused = models.BooleanField(
        default=False, help_text="Afterwards the simulator catches up on the days it missed."
    )

    class Meta:
        db_table = "simulation"
        verbose_name_plural = "simulation"
        constraints = [models.CheckConstraint(condition=Q(id=1), name="only_one_simulation")]

    def __str__(self) -> str:
        return f"Simulated until {self.simulated_until}"

    @property
    def is_behind(self) -> bool:
        """Whether there are days to simulate."""
        return not self.is_paused and self.simulated_until < timezone.localdate()
