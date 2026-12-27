import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

ORIGINS = [
    ("northwind", "Northwind"),
    ("staff", "Staff"),
    ("portal", "Customer portal"),
    ("simulator", "Simulator"),
]


class Migration(migrations.Migration):
    """
    Tells where a placed order came from, and keeps a record of cancelled orders.

    Changes ``placed_orders`` and points a new table at ``customers`` and ``auth_user``. It waits
    for anyone who is writing to those three, so stop the site first.
    """

    dependencies = [
        ("main", "0008_name_every_product_list"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="placedorder",
            name="origin",
            field=models.CharField(choices=ORIGINS, db_default="staff", max_length=10),
        ),
        migrations.CreateModel(
            name="CancelledOrder",
            fields=[
                ("order_id", models.SmallIntegerField(primary_key=True, serialize=False)),
                ("order_date", models.DateField(null=True)),
                ("value", models.DecimalField(decimal_places=2, max_digits=14)),
                ("cancelled_at", models.DateTimeField(auto_now_add=True)),
                (
                    "cancelled_by",
                    models.ForeignKey(
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="cancelled_orders",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "customer",
                    models.ForeignKey(
                        null=True,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="cancelled_orders",
                        to="main.customer",
                    ),
                ),
            ],
            options={
                "db_table": "cancelled_orders",
                "ordering": ["-cancelled_at"],
            },
        ),
    ]
