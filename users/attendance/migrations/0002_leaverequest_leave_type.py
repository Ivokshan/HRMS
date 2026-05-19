from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("attendance", "0001_initial"),
    ]

    operations = [
        migrations.AddField(
            model_name="leaverequest",
            name="leave_type",
            field=models.CharField(
                choices=[("full_day", "Full Day"), ("half_day", "Half Day")],
                default="full_day",
                max_length=20,
            ),
        ),
    ]
