import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models

STATUSES = [
    ("requested", "Requested"),
    ("offered", "Offered"),
    ("expired", "Expired"),
    ("accepted", "Accepted"),
    ("declined", "Declined"),
    ("refused", "No offer"),
]


class Migration(migrations.Migration):
    """
    Adds the accounts of customers and their quotes.

    The new tables point at ``customers``, ``products``, ``shippers`` and ``auth_user``, so this
    waits for anyone who is writing to those four. Stop the site first.
    """

    initial = True

    dependencies = [
        ("main", "0010_existing_accounts_join_the_office"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="CustomerAccess",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("invited_at", models.DateTimeField(auto_now_add=True)),
                (
                    "customer",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="access",
                        to="main.customer",
                    ),
                ),
                (
                    "invited_by",
                    models.ForeignKey(
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="invitations",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "user",
                    models.OneToOneField(
                        null=True,
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="customer_access",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "verbose_name_plural": "customer access",
                "db_table": "customer_access",
            },
        ),
        migrations.CreateModel(
            name="Quote",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("status", models.CharField(choices=STATUSES, default="requested", max_length=10)),
                ("requested_at", models.DateTimeField(auto_now_add=True)),
                ("message", models.TextField(blank=True)),
                ("answer", models.TextField(blank=True)),
                ("freight", models.DecimalField(decimal_places=2, max_digits=7, null=True)),
                ("valid_until", models.DateField(null=True)),
                (
                    "answered_by",
                    models.ForeignKey(
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="answered_quotes",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "customer",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="quotes",
                        to="main.customer",
                    ),
                ),
                (
                    "order",
                    models.OneToOneField(
                        db_constraint=False,
                        null=True,
                        on_delete=django.db.models.deletion.DO_NOTHING,
                        related_name="quote",
                        to="main.order",
                    ),
                ),
                (
                    "requested_by",
                    models.ForeignKey(
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="requested_quotes",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "shipper",
                    models.ForeignKey(
                        null=True,
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="quotes",
                        to="main.shipper",
                    ),
                ),
            ],
            options={
                "db_table": "quotes",
            },
        ),
        migrations.CreateModel(
            name="QuoteLine",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                ("quantity", models.PositiveSmallIntegerField()),
                ("offered_price", models.DecimalField(decimal_places=2, max_digits=10, null=True)),
                ("discount", models.DecimalField(decimal_places=2, default=0, max_digits=3)),
                (
                    "product",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="quote_lines",
                        to="main.product",
                    ),
                ),
                (
                    "quote",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="lines",
                        to="portal.quote",
                    ),
                ),
            ],
            options={
                "db_table": "quote_lines",
                "constraints": [
                    models.UniqueConstraint(
                        fields=("quote", "product"), name="unique_product_in_quote"
                    )
                ],
            },
        ),
    ]
