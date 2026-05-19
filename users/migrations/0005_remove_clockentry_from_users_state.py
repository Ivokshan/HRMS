from django.db import migrations


class Migration(migrations.Migration):

    dependencies = [
        ("users", "0004_clockentry_unique_per_day"),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.DeleteModel(name="ClockEntry"),
            ],
            database_operations=[],
        ),
    ]
