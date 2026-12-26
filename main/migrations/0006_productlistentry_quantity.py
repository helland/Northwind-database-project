from django.db import migrations, models
from django.db.models import Count, Min


def merge_duplicates(apps, schema_editor):
    """Turn a product that is in a list several times into one entry with that quantity."""
    ProductListEntry = apps.get_model("main", "ProductListEntry")
    duplicates = (
        ProductListEntry.objects.values("product_list", "product")
        .annotate(first_entry=Min("entry_id"), times=Count("entry_id"))
        .filter(times__gt=1)
    )
    for duplicate in duplicates:
        entries = ProductListEntry.objects.filter(
            product_list=duplicate["product_list"], product=duplicate["product"]
        )
        entries.exclude(entry_id=duplicate["first_entry"]).delete()
        entries.update(quantity=duplicate["times"])


class Migration(migrations.Migration):

    dependencies = [
        ("main", "0005_category_customer_customercustomerdemo_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="productlistentry",
            name="quantity",
            field=models.PositiveIntegerField(default=1),
        ),
        migrations.RunPython(merge_duplicates, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="productlistentry",
            constraint=models.UniqueConstraint(
                fields=("product_list", "product"), name="unique_product_in_list"
            ),
        ),
    ]
