from django.db import migrations, models
import django.db.models.deletion


def deduplicate_leave_configs(apps, schema_editor):
    LeaveApprovalConfig = apps.get_model("attendance", "LeaveApprovalConfig")

    keepers_by_request_type = {}
    duplicate_ids = []

    for config in LeaveApprovalConfig.objects.order_by("request_type", "id"):
        existing_id = keepers_by_request_type.get(config.request_type)
        if existing_id is None:
            keepers_by_request_type[config.request_type] = config.id
            continue
        duplicate_ids.append(config.id)

    if duplicate_ids:
        LeaveApprovalConfig.objects.filter(id__in=duplicate_ids).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("attendance", "0007_leave_request_types_and_permission_hours"),
    ]

    operations = [
        migrations.RunPython(
            deduplicate_leave_configs,
            migrations.RunPython.noop,
        ),
        migrations.RenameField(
            model_name="leaveapprovalconfig",
            old_name="level",
            new_name="approval_level",
        ),
        migrations.RemoveField(
            model_name="leaveapprovalconfig",
            name="requester_role",
        ),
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
        migrations.AlterModelOptions(
            name="leaveapprovalconfig",
            options={"ordering": ["request_type", "approval_level"]},
        ),
        migrations.AddConstraint(
            model_name="leaveapprovalconfig",
            constraint=models.UniqueConstraint(
                fields=("request_type",),
                name="unique_leave_approval_config_per_request_type",
            ),
        ),
        migrations.AddField(
            model_name="leaverequestapprovalstep",
            name="approver_user",
            field=models.ForeignKey(
                blank=True,
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name="assigned_leave_approval_steps",
                to="app.customuser",
            ),
        ),
        migrations.DeleteModel(
            name="LeaveApprovalConfigStep",
        ),
    ]
