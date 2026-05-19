from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("users", "0008_alter_customuser_manager"),
    ]

    operations = [
        migrations.AddField(
            model_name="customuser",
            name="reports_to",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="reportees",
                to="users.customuser",
            ),
        ),
    ]
