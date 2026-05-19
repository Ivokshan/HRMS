from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("attendance", "0006_configurable_leave_workflow"),
    ]

    operations = [
        migrations.AlterField(
            model_name="leaveapprovalconfig",
            name="request_type",
            field=models.CharField(
                choices=[
                    ("full_day", "Full Day"),
                    ("half_day", "Half Day"),
                    ("wfh", "WFH"),
                    ("permission", "Permission"),
                ],
                default="full_day",
                max_length=50,
            ),
        ),
        migrations.AlterField(
            model_name="leaverequest",
            name="request_type",
            field=models.CharField(
                choices=[
                    ("full_day", "Full Day"),
                    ("half_day", "Half Day"),
                    ("wfh", "WFH"),
                    ("permission", "Permission"),
                ],
                default="full_day",
                max_length=50,
            ),
        ),
        migrations.AlterField(
            model_name="leaverequest",
            name="leave_type",
            field=models.CharField(
                choices=[
                    ("full_day", "Full Day"),
                    ("half_day", "Half Day"),
                    ("wfh", "WFH"),
                    ("permission", "Permission"),
                ],
                default="full_day",
                max_length=20,
            ),
        ),
        migrations.AddField(
            model_name="leaverequest",
            name="permission_hours",
            field=models.DecimalField(blank=True, decimal_places=1, max_digits=3, null=True),
        ),
    ]
