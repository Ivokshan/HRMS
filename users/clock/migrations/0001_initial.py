import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    initial = True

    dependencies = [
        ("users", "0005_remove_clockentry_from_users_state"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.SeparateDatabaseAndState(
            state_operations=[
                migrations.CreateModel(
                    name="ClockEntry",
                    fields=[
                        ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                        ("work_date", models.DateField(default=django.utils.timezone.localdate)),
                        ("clock_in_at", models.DateTimeField()),
                        ("clock_out_at", models.DateTimeField(blank=True, null=True)),
                        (
                            "user",
                            models.ForeignKey(
                                on_delete=django.db.models.deletion.CASCADE,
                                related_name="clock_entries",
                                to=settings.AUTH_USER_MODEL,
                            ),
                        ),
                    ],
                    options={
                        "ordering": ["-clock_in_at"],
                        "db_table": "users_clockentry",
                    },
                ),
                migrations.AddConstraint(
                    model_name="clockentry",
                    constraint=models.UniqueConstraint(
                        fields=("user", "work_date"),
                        name="unique_clock_entry_per_user_per_day",
                    ),
                ),
            ],
            database_operations=[],
        ),
    ]
