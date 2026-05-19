from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("recruitment", "0027_recruitmentdetails_offer_letter_amount_per_annum_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="staffrequest",
            name="closed_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
