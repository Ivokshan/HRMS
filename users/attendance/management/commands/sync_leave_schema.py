from django.core.management.base import BaseCommand
from django.db import connection

from attendance.models import LeaveApprovalConfig, LeaveRequest, LeaveRequestApprovalStep, LeaveRequestType


class Command(BaseCommand):
    help = "Create or update leave-management tables when migrations are disabled."

    def handle(self, *args, **options):
        existing_tables = set(connection.introspection.table_names())

        if LeaveRequestType._meta.db_table not in existing_tables:
            with connection.schema_editor() as schema_editor:
                schema_editor.create_model(LeaveRequestType)
            self.stdout.write(self.style.SUCCESS("Created attendance_leaverequesttype"))
        else:
            self.stdout.write("attendance_leaverequesttype already exists")

        self._sync_leave_approval_config()
        self._sync_leave_request_type()
        self._sync_leave_request()
        self._sync_leave_request_approval_step()
        self._seed_defaults()

        self.stdout.write(self.style.SUCCESS("Leave schema is ready"))

    def _table_columns(self, table_name):
        with connection.cursor() as cursor:
            return {
                column.name
                for column in connection.introspection.get_table_description(cursor, table_name)
            }

    def _sync_leave_approval_config(self):
        table = LeaveApprovalConfig._meta.db_table
        columns = self._table_columns(table)

        with connection.cursor() as cursor:
            if "approval_level" not in columns and "level" in columns:
                cursor.execute(f'ALTER TABLE "{table}" RENAME COLUMN "level" TO "approval_level"')
                self.stdout.write("Renamed leave approval level column")
            elif "approval_level" not in columns:
                cursor.execute(f'ALTER TABLE "{table}" ADD COLUMN "approval_level" integer NOT NULL DEFAULT 1')
                self.stdout.write("Added leave approval level column")

            if "requester_role_id" in columns:
                cursor.execute(f'ALTER TABLE "{table}" DROP COLUMN "requester_role_id" CASCADE')
                self.stdout.write("Dropped legacy requester_role_id from leave approval config")

    def _sync_leave_request_type(self):
        table = LeaveRequestType._meta.db_table
        columns = self._table_columns(table)

        fields_to_add = [
            field_name
            for field_name in ["is_lop", "consecutive_limit", "monthly_limit"]
            if field_name not in columns
        ]

        if not fields_to_add:
            return

        with connection.schema_editor() as schema_editor:
            for field_name in fields_to_add:
                field = LeaveRequestType._meta.get_field(field_name)
                schema_editor.add_field(LeaveRequestType, field)
                self.stdout.write(f"Added {field_name} to attendance_leaverequesttype")

    def _sync_leave_request(self):
        table = LeaveRequest._meta.db_table
        columns = self._table_columns(table)

        if "leave_request_type_id" in columns:
            return

        field = LeaveRequest._meta.get_field("leave_request_type")
        with connection.schema_editor() as schema_editor:
            schema_editor.add_field(LeaveRequest, field)
        self.stdout.write("Added leave_request_type_id to attendance_leaverequest")

    def _sync_leave_request_approval_step(self):
        table = LeaveRequestApprovalStep._meta.db_table
        columns = self._table_columns(table)

        if "approver_user_id" in columns:
            return

        field = LeaveRequestApprovalStep._meta.get_field("approver_user")
        with connection.schema_editor() as schema_editor:
            schema_editor.add_field(LeaveRequestApprovalStep, field)
        self.stdout.write("Added approver_user_id to attendance_leaverequestapprovalstep")

    def _seed_defaults(self):
        defaults = [
            ("Full Day", "full_day", LeaveRequestType.UNIT_DAYS, LeaveRequestType.GROUP_REGULAR, "1.00", False),
            ("Half Day", "half_day", LeaveRequestType.UNIT_DAYS, LeaveRequestType.GROUP_REGULAR, "0.50", False),
            ("WFH", "wfh", LeaveRequestType.UNIT_DAYS, LeaveRequestType.GROUP_REGULAR, "1.00", False),
            ("Permission", "permission", LeaveRequestType.UNIT_HOURS, LeaveRequestType.GROUP_REGULAR, "3.00", False),
            ("LOP", "lop_days", LeaveRequestType.UNIT_DAYS, LeaveRequestType.GROUP_REGULAR, "0.01", True),
            ("LOP", "lop_hours", LeaveRequestType.UNIT_HOURS, LeaveRequestType.GROUP_REGULAR, "0.01", True),
            ("Full Day", "full_day", LeaveRequestType.UNIT_DAYS, LeaveRequestType.GROUP_INTERN, "1.00", False),
            ("Half Day", "half_day", LeaveRequestType.UNIT_DAYS, LeaveRequestType.GROUP_INTERN, "0.50", False),
            ("Permission", "permission", LeaveRequestType.UNIT_HOURS, LeaveRequestType.GROUP_INTERN, "3.00", False),
            ("LOP", "lop_days", LeaveRequestType.UNIT_DAYS, LeaveRequestType.GROUP_INTERN, "0.01", True),
            ("LOP", "lop_hours", LeaveRequestType.UNIT_HOURS, LeaveRequestType.GROUP_INTERN, "0.01", True),
        ]

        request_type_codes = set()
        for name, code, unit, employee_group, allowance, is_lop in defaults:
            request_type_codes.add(code)
            leave_type, _ = LeaveRequestType.objects.get_or_create(
                code=code,
                employee_group=employee_group,
                defaults={
                    "name": name,
                    "unit": unit,
                    "allowance": allowance,
                    "is_active": True,
                    "is_lop": is_lop,
                },
            )
            if leave_type.is_lop != is_lop:
                leave_type.is_lop = is_lop
                leave_type.save(update_fields=["is_lop"])

        for code in request_type_codes:
            configs = list(LeaveApprovalConfig.objects.filter(request_type=code).order_by("id"))
            if not configs:
                LeaveApprovalConfig.objects.create(
                    request_type=code,
                    approval_level=1,
                    is_active=True,
                )
                continue

            config = configs[0]
            updates = []
            if not config.is_active:
                config.is_active = True
                updates.append("is_active")
            if config.approval_level < 1:
                config.approval_level = 1
                updates.append("approval_level")
            if updates:
                config.save(update_fields=updates)

            if len(configs) > 1:
                LeaveApprovalConfig.objects.filter(
                    id__in=[duplicate.id for duplicate in configs[1:]]
                ).update(is_active=False)

        self.stdout.write("Seeded default leave request types and approval configs")
