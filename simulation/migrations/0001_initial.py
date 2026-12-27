from django.db import migrations, models


class Migration(migrations.Migration):
    """Adds the state of the simulator. No existing table is locked."""

    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="Simulation",
            fields=[
                (
                    "id",
                    models.PositiveSmallIntegerField(
                        default=1, editable=False, primary_key=True, serialize=False
                    ),
                ),
                (
                    "years_moved",
                    models.PositiveSmallIntegerField(
                        help_text="How far Northwind's own dates were moved."
                    ),
                ),
                (
                    "started_on",
                    models.DateField(help_text="The day of Northwind's own last order."),
                ),
                ("simulated_until", models.DateField()),
                (
                    "is_paused",
                    models.BooleanField(
                        default=False,
                        help_text="Afterwards the simulator catches up on the days it missed.",
                    ),
                ),
            ],
            options={
                "verbose_name_plural": "simulation",
                "db_table": "simulation",
                "constraints": [
                    models.CheckConstraint(condition=models.Q(("id", 1)), name="only_one_simulation")
                ],
            },
        ),
    ]
