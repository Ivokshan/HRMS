from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("users", "0006_passwordresetcode"),
    ]

    operations = [
        migrations.AddField(
            model_name="customuser",
            name="tech_lead",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="direct_reports",
                to="users.customuser",
            ),
        ),
    ]
