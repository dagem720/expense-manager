from django.db import migrations

DEFAULT_CATEGORIES = ["Food", "Travel", "Bills", "Shopping", "Entertainment", "Health", "Other"]


def seed_categories(apps, schema_editor):
    Category = apps.get_model("expenses", "Category")
    Category.objects.bulk_create(
        [Category(name=name, is_default=True) for name in DEFAULT_CATEGORIES],
        ignore_conflicts=True,
    )


def remove_categories(apps, schema_editor):
    Category = apps.get_model("expenses", "Category")
    Category.objects.filter(is_default=True, name__in=DEFAULT_CATEGORIES).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("expenses", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(seed_categories, remove_categories),
    ]
