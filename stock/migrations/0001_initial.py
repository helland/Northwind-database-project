import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

ORIGINS = [
    ("northwind", "Northwind"),
    ("staff", "Staff"),
    ("portal", "Customer portal"),
    ("simulator", "Simulator"),
]
REASONS = [
    ("sold", "Sold"),
    ("cancelled", "Order cancelled"),
    ("received", "Received"),
    ("counted", "Stock count"),
]


class Migration(migrations.Migration):
    """
    Adds purchases and the stock ledger.

    The new tables point at ``suppliers``, ``products`` and ``auth_user``, so this waits for anyone
    who is writing to those three. Stop the site first.
    """

    initial = True

    dependencies = [
        ("main", "0010_existing_accounts_join_the_office"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="Purchase",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("origin", models.CharField(choices=ORIGINS, max_length=10)),
                ("ordered_on", models.DateField()),
                ("expected_on", models.DateField()),
                ("closed_on", models.DateField(null=True)),
                ("is_cancelled", models.BooleanField(default=False)),
                (
                    "placed_by",
                    models.ForeignKey(
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="purchases",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "supplier",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="purchases",
                        to="main.supplier",
                    ),
                ),
            ],
            options={"db_table": "purchases"},
        ),
        migrations.CreateModel(
            name="PurchaseLine",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("quantity", models.PositiveSmallIntegerField()),
                ("received", models.PositiveSmallIntegerField(default=0)),
                (
                    "product",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="purchase_lines",
                        to="main.product",
                    ),
                ),
                (
                    "purchase",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="lines",
                        to="stock.purchase",
                    ),
                ),
            ],
            options={
                "db_table": "purchase_lines",
                "constraints": [
                    models.UniqueConstraint(
                        fields=("purchase", "product"), name="unique_product_in_purchase"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("received__lte", models.F("quantity"))),
                        name="received_no_more_than_ordered",
                    ),
                ],
            },
        ),
        migrations.CreateModel(
            name="StockMovement",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("moved_on", models.DateField()),
                ("quantity", models.IntegerField()),
                ("reason", models.CharField(choices=REASONS, max_length=10)),
                ("note", models.CharField(blank=True, max_length=200)),
                (
                    "moved_by",
                    models.ForeignKey(
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="stock_movements",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "order",
                    models.ForeignKey(
                        db_constraint=False,
                        null=True,
                        on_delete=django.db.models.deletion.DO_NOTHING,
                        related_name="movements",
                        to="main.order",
                    ),
                ),
                (
                    "product",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="movements",
                        to="main.product",
                    ),
                ),
                (
                    "purchase",
                    models.ForeignKey(
                        null=True,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="movements",
                        to="stock.purchase",
                    ),
                ),
            ],
            options={"db_table": "stock_movements"},
        ),
    ]
