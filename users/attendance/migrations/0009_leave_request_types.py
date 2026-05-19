from django.db import migrations, models
import django.db.models.deletion


def seed_default_leave_request_types(apps, schema_editor):
    LeaveRequestType = apps.get_model("attendance", "LeaveRequestType")

    defaults = [
        ("Full Day", "full_day", "days", "regular", "1.00"),
        ("Half Day", "half_day", "days", "regular", "0.50"),
        ("WFH", "wfh", "days", "regular", "1.00"),
        ("Permission", "permission", "hours", "regular", "3.00"),
        ("Full Day", "full_day", "days", "intern", "1.00"),
        ("Half Day", "half_day", "days", "intern", "0.50"),
        ("Permission", "permission", "hours", "intern", "3.00"),
    ]

    for name, code, unit, employee_group, allowance in defaults:
        LeaveRequestType.objects.get_or_create(
            code=code,
            employee_group=employee_group,
            defaults={
                "name": name,
                "unit": unit,
                "allowance": allowance,
                "is_active": True,
            },
        )


class Migration(migrations.Migration):

    dependencies = [
        ("attendance", "0008_leave_approval_levels_from_mapping"),
    ]

    operations = [
        migrations.CreateModel(
            name="LeaveRequestType",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("name", models.CharField(max_length=100)),
                ("code", models.SlugField(max_length=120)),
                ("unit", models.CharField(choices=[("days", "Days"), ("hours", "Hours")], max_length=10)),
                ("employee_group", models.CharField(choices=[("regular", "Regular"), ("intern", "Intern")], default="regular", max_length=20)),
                ("allowance", models.DecimalField(decimal_places=2, max_digits=6)),
                ("is_active", models.BooleanField(default=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={
                "ordering": ["employee_group", "name"],
            },
        ),
        migrations.AddConstraint(
            model_name="leaverequesttype",
            constraint=models.UniqueConstraint(fields=("code", "employee_group"), name="unique_leave_request_type_code_per_group"),
        ),
        migrations.AlterField(
            model_name="leaveapprovalconfig",
            name="request_type",
            field=models.CharField(max_length=120),
        ),
        migrations.AlterField(
            model_name="leaverequest",
            name="leave_type",
            field=models.CharField(default="full_day", max_length=120),
        ),
        migrations.AlterField(
            model_name="leaverequest",
            name="request_type",
            field=models.CharField(default="full_day", max_length=120),
        ),
        migrations.AddField(
            model_name="leaverequest",
            name="leave_request_type",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="leave_requests", to="attendance.leaverequesttype"),
        ),
        migrations.RunPython(seed_default_leave_request_types, migrations.RunPython.noop),
    ]
