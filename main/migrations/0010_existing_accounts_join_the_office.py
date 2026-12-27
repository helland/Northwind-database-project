from django.db import migrations

# What the roles could do while every account still saw all pages
OLD_ROLES = {
    "Sales": {"add_placedorder", "delete_placedorder"},
    "Warehouse": {"change_placedorder"},
}


def join_the_office(apps, schema_editor):
    """Give every account the role that shows the office pages, which it could see before."""
    Group = apps.get_model("auth", "Group")
    office, _ = Group.objects.get_or_create(name="Office")
    office.user_set.set(apps.get_model("auth", "User").objects.all())
    # A role that nobody changed loses its permissions here. ``create_roles`` runs after every
    # migrate and gives a role without permissions the current ones.
    for role in Group.objects.filter(name__in=OLD_ROLES):
        permissions = set(role.permissions.values_list("codename", flat=True))
        if permissions == OLD_ROLES[role.name]:
            role.permissions.clear()


class Migration(migrations.Migration):

    dependencies = [
        ("main", "0009_placedorder_origin_cancelledorder"),
        ("auth", "0012_alter_user_first_name_max_length"),
    ]

    operations = [
        migrations.RunPython(join_the_office, migrations.RunPython.noop),
    ]
