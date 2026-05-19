from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("recruitment", "0028_staffrequest_closed_at"),
    ]

    operations = [
        migrations.AddField(
            model_name="feedback",
            name="rejection_reason",
            field=models.CharField(blank=True, default="", max_length=500),
        ),
        migrations.AddField(
            model_name="screening",
            name="rejection_reason",
            field=models.CharField(blank=True, default="", max_length=500),
        ),
        migrations.AddField(
            model_name="staffrequest",
            name="rejection_reason",
            field=models.CharField(blank=True, default="", max_length=500),
        ),
    ]
