from django.db import migrations, models


def deduplicate_clock_entries(apps, schema_editor):
    ClockEntry = apps.get_model("users", "ClockEntry")

    duplicate_groups = (
        ClockEntry.objects.values("user_id", "work_date")
        .annotate(entry_count=models.Count("id"))
        .filter(entry_count__gt=1)
    )

    for group in duplicate_groups:
        entries = list(
            ClockEntry.objects.filter(
                user_id=group["user_id"],
                work_date=group["work_date"],
            ).order_by("clock_in_at", "id")
        )
        primary_entry = entries[0]

        earliest_clock_in = primary_entry.clock_in_at
        latest_clock_out = None

        for entry in entries:
            if entry.clock_in_at < earliest_clock_in:
                earliest_clock_in = entry.clock_in_at

            if entry.clock_out_at is not None and (
                latest_clock_out is None or entry.clock_out_at > latest_clock_out
            ):
                latest_clock_out = entry.clock_out_at

        primary_entry.clock_in_at = earliest_clock_in
        primary_entry.clock_out_at = latest_clock_out
        primary_entry.save(update_fields=["clock_in_at", "clock_out_at"])

        ClockEntry.objects.filter(
            user_id=group["user_id"],
            work_date=group["work_date"],
        ).exclude(id=primary_entry.id).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("users", "0003_clockentry"),
    ]

    operations = [
        migrations.RunPython(deduplicate_clock_entries, migrations.RunPython.noop),
        migrations.AddConstraint(
            model_name="clockentry",
            constraint=models.UniqueConstraint(
                fields=("user", "work_date"),
                name="unique_clock_entry_per_user_per_day",
            ),
        ),
    ]
