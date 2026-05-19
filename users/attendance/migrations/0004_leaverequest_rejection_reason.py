from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("attendance", "0003_leaverequest_tech_lead_status"),
    ]

    operations = [
        migrations.AddField(
            model_name="leaverequest",
            name="rejection_reason",
            field=models.CharField(blank=True, default="", max_length=500),
        ),
    ]
