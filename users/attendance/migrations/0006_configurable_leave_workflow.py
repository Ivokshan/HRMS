from django.conf import settings
from django.db import migrations, models
import django.db.models.deletion


def clear_old_leave_requests(apps, schema_editor):
    LeaveRequest = apps.get_model("attendance", "LeaveRequest")
    LeaveRequest.objects.all().delete()


class Migration(migrations.Migration):

    dependencies = [
        ("recruitment", "0029_rejection_reasons"),
        ("attendance", "0005_leavemonthlysummary"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RunPython(clear_old_leave_requests, migrations.RunPython.noop),
        migrations.DeleteModel(
            name="LeaveMonthlySummary",
        ),
        migrations.CreateModel(
            name="LeaveApprovalConfig",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("request_type", models.CharField(choices=[("leave", "Leave")], default="leave", max_length=50)),
                ("level", models.PositiveIntegerField()),
                ("is_active", models.BooleanField(default=True)),
                (
                    "requester_role",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="leave_approval_configs",
                        to="recruitment.role",
                    ),
                ),
            ],
            options={
                "ordering": ["requester_role_id", "request_type", "level"],
            },
        ),
        migrations.RemoveField(
            model_name="leaverequest",
            name="cto_status",
        ),
        migrations.RemoveField(
            model_name="leaverequest",
            name="hr_status",
        ),
        migrations.RemoveField(
            model_name="leaverequest",
            name="manager_status",
        ),
        migrations.RemoveField(
            model_name="leaverequest",
            name="tech_lead_status",
        ),
        migrations.AlterField(
            model_name="leaverequest",
            name="final_status",
            field=models.CharField(choices=[("pending", "Pending"), ("approved", "Approved"), ("rejected", "Rejected")], default="pending", max_length=20),
        ),
        migrations.AddField(
            model_name="leaverequest",
            name="request_type",
            field=models.CharField(choices=[("leave", "Leave")], default="leave", max_length=50),
        ),
        migrations.AddField(
            model_name="leaverequest",
            name="config",
            field=models.ForeignKey(blank=True, null=True, on_delete=django.db.models.deletion.PROTECT, related_name="leave_requests", to="attendance.leaveapprovalconfig"),
        ),
        migrations.CreateModel(
            name="LeaveApprovalConfigStep",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("step_number", models.PositiveIntegerField()),
                (
                    "approver_role",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="leave_approval_config_steps",
                        to="recruitment.role",
                    ),
                ),
                (
                    "config",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="steps",
                        to="attendance.leaveapprovalconfig",
                    ),
                ),
            ],
            options={
                "ordering": ["step_number"],
            },
        ),
        migrations.CreateModel(
            name="LeaveRequestApprovalStep",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("status", models.CharField(choices=[("pending", "Pending"), ("approved", "Approved"), ("rejected", "Rejected")], default="pending", max_length=20)),
                ("rejection_reason", models.CharField(blank=True, default="", max_length=500)),
                ("step_number", models.PositiveIntegerField()),
                ("acted_at", models.DateTimeField(blank=True, null=True)),
                (
                    "action_by",
                    models.ForeignKey(
                        blank=True,
                        null=True,
                        on_delete=django.db.models.deletion.SET_NULL,
                        related_name="approved_leave_steps",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
                (
                    "approver_role",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="leave_request_approval_steps",
                        to="recruitment.role",
                    ),
                ),
                (
                    "leave_request",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="approval_steps",
                        to="attendance.leaverequest",
                    ),
                ),
            ],
            options={
                "ordering": ["step_number"],
            },
        ),
        migrations.AddConstraint(
            model_name="leaveapprovalconfigstep",
            constraint=models.UniqueConstraint(fields=("config", "step_number"), name="unique_leave_approval_config_step"),
        ),
        migrations.AddConstraint(
            model_name="leaverequestapprovalstep",
            constraint=models.UniqueConstraint(fields=("leave_request", "step_number"), name="unique_leave_request_approval_step"),
        ),
        migrations.AlterField(
            model_name="leaverequest",
            name="config",
            field=models.ForeignKey(on_delete=django.db.models.deletion.PROTECT, related_name="leave_requests", to="attendance.leaveapprovalconfig"),
        ),
    ]
