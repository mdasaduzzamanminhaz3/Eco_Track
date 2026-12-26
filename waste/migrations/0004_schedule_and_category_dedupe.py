import re

from django.db import migrations, models


def _canonical_key(name):
    normalized = re.sub(r"[^a-z0-9]", "", (name or "").lower())
    if "metal" in normalized or "aluminium" in normalized or "aluminum" in normalized:
        return "metal"
    return normalized


def dedupe_categories(apps, schema_editor):
    """Collapse spelling-variant categories, keeping the highest rate.

    Live DB had e.g. 'E-waste' 50 pts/kg AND 'E-Waste' 20 pts/kg, 'Metal'
    15 AND 'Metal / Aluminum' 40. Pickups pointing at a duplicate are
    reassigned to the kept row before the duplicate is deleted.
    """
    WasteCategory = apps.get_model("waste", "WasteCategory")
    PickupRequest = apps.get_model("waste", "PickupRequest")

    groups = {}
    for category in WasteCategory.objects.all():
        groups.setdefault(_canonical_key(category.name), []).append(category)

    for key, categories in groups.items():
        # Highest points rate wins; tie-break lowest id (oldest row).
        categories.sort(key=lambda c: (-c.points_multiplier, c.id))
        keeper = categories[0]
        for duplicate in categories[1:]:
            PickupRequest.objects.filter(category=duplicate).update(category=keeper)
            duplicate.delete()
        keeper.canonical_key = key
        keeper.save(update_fields=["canonical_key"])


class Migration(migrations.Migration):
    # Non-atomic: dedupe DELETEs queue FK trigger events on Postgres, and
    # the following ALTER TABLE (unique canonical_key) cannot run in the
    # same transaction ("cannot ALTER TABLE ... pending trigger events").
    atomic = False

    dependencies = [
        ("waste", "0003_recyclinghub_pickuprequest_notes_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="pickuprequest",
            name="scheduled_date",
            field=models.DateField(blank=True, null=True, verbose_name="Scheduled Date"),
        ),
        migrations.AddField(
            model_name="pickuprequest",
            name="scheduled_slot",
            field=models.CharField(
                blank=True,
                choices=[
                    ("MORNING", "Morning (9 AM - 12 PM)"),
                    ("AFTERNOON", "Afternoon (12 - 3 PM)"),
                    ("EVENING", "Evening (3 - 6 PM)"),
                ],
                default="",
                max_length=20,
                verbose_name="Scheduled Time Slot",
            ),
        ),
        # Add canonical_key non-unique first, dedupe + populate, then
        # enforce uniqueness so variants can never come back.
        migrations.AddField(
            model_name="wastecategory",
            name="canonical_key",
            field=models.CharField(default="", editable=False, max_length=100),
        ),
        migrations.RunPython(dedupe_categories, migrations.RunPython.noop),
        migrations.AlterField(
            model_name="wastecategory",
            name="canonical_key",
            field=models.CharField(editable=False, max_length=100, unique=True),
        ),
    ]
