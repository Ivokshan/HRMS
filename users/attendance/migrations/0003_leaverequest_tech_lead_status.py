from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("attendance", "0002_leaverequest_leave_type"),
    ]

    operations = [
        migrations.AddField(
            model_name="leaverequest",
            name="tech_lead_status",
            field=models.CharField(
                choices=[
                    ("pending", "Pending"),
                    ("approved", "Approved"),
                    ("rejected", "Rejected"),
                    ("not_required", "Not Required"),
                ],
                default="not_required",
                max_length=20,
            ),
        ),
    ]
