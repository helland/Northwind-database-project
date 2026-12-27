"""Admin for the simulator. It can be paused here, and two commands start it and take it back."""

from __future__ import annotations

from django.contrib import admin
from django.forms import ModelForm
from django.http import HttpRequest

from .models import Simulation


@admin.register(Simulation)
class SimulationAdmin(admin.ModelAdmin):
    list_display = ("simulated_until", "started_on", "years_moved", "is_paused")
    readonly_fields = ("simulated_until", "started_on", "years_moved")

    def has_add_permission(self, request: HttpRequest) -> bool:
        return False

    def has_delete_permission(self, request: HttpRequest, obj: Simulation | None = None) -> bool:
        return False

    def save_model(
        self, request: HttpRequest, obj: Simulation, form: ModelForm, change: bool
    ) -> None:
        """Save the pause only. The simulator may be a day further than when the page was opened."""
        obj.save(update_fields=form.changed_data)
