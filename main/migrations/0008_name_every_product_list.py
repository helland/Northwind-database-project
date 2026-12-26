from django.db import migrations, models


class Migration(migrations.Migration):
    """Lists without a name, which only the admin could make, are called "Unnamed list"."""

    dependencies = [
        ("main", "0007_placedorder"),
    ]

    operations = [
        migrations.AlterField(
            model_name="productlist",
            name="name",
            field=models.CharField(default="Unnamed list", max_length=255),
            preserve_default=False,
        ),
    ]
