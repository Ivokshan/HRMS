from calendar import monthrange
from datetime import date, timedelta
from decimal import Decimal

from django.db.models import Q
from django.utils.text import slugify
from django.utils import timezone
from rest_framework import serializers

from attendance.models import (
    Holiday,
    LeaveApprovalConfig,
    LeaveRequest,
    LeaveRequestApprovalStep,
    LeaveRequestType,
)
from clock.models import ClockEntry
from clock.utils import get_office_today
from app.access import get_reporting_chain, is_hr
from app.models import Role


def _is_intern_user(user):
    employee_type = getattr(
        getattr(getattr(getattr(user, "candidate", None), "job_id", None), "employee_type", None),
        "employee_type",
        "",
    )
    return str(employee_type).strip().lower() == "intern"


def _get_employee_group_for_user(user):
    return LeaveRequestType.GROUP_INTERN if _is_intern_user(user) else LeaveRequestType.GROUP_REGULAR


def _get_leave_usage_start():
    today = get_office_today()
    return date(today.year, 1, 1)


def _calculate_leave_quantity(leave_request):
    if leave_request.leave_request_type_id and leave_request.leave_request_type.unit == LeaveRequestType.UNIT_HOURS:
        return leave_request.permission_hours or Decimal("0")
    if leave_request.leave_request_type_id and leave_request.leave_request_type.is_lop:
        return Decimal("0.5")
    return leave_request.get_duration_days()


def get_leave_balance_payload(user):
    employee_group = _get_employee_group_for_user(user)
    leave_types = list(
        LeaveRequestType.objects.filter(
            employee_group=employee_group,
            is_active=True,
        ).order_by("is_lop", "name")
    )
    usage_by_type_id = {}
    lop_days = Decimal("0")
    lop_hours = Decimal("0")

    leave_requests = (
        LeaveRequest.objects.select_related("leave_request_type")
        .filter(
            user=user,
            start_date__gte=_get_leave_usage_start(),
        )
        .exclude(final_status=LeaveRequest.STATUS_REJECTED)
    )

    for leave_request in leave_requests:
        if leave_request.leave_request_type_id is None:
            continue

        quantity = _calculate_leave_quantity(leave_request)
        if leave_request.leave_request_type.is_lop:
            if leave_request.leave_request_type.unit == LeaveRequestType.UNIT_HOURS:
                lop_hours += quantity
            else:
                lop_days += quantity
            continue

        usage_by_type_id[leave_request.leave_request_type_id] = (
            usage_by_type_id.get(leave_request.leave_request_type_id, Decimal("0")) + quantity
        )

    balances = []
    available_paid_types = []
    lop_types = []
    has_exhausted_paid_type = False
    for leave_type in leave_types:
        used = usage_by_type_id.get(leave_type.id, Decimal("0"))
        remaining = max(leave_type.allowance - used, Decimal("0"))
        item = {
            "id": leave_type.id,
            "name": leave_type.name,
            "code": leave_type.code,
            "unit": leave_type.unit,
            "allowance": leave_type.allowance,
            "monthly_limit": leave_type.monthly_limit,
            "consecutive_limit": leave_type.consecutive_limit,
            "used": used,
            "remaining": remaining,
            "employee_group": leave_type.employee_group,
            "is_lop": leave_type.is_lop,
        }
        balances.append(item)

        if leave_type.is_lop:
            lop_types.append(item)
        elif remaining > 0:
            available_paid_types.append(item)
        else:
            has_exhausted_paid_type = True

    available_request_types = list(available_paid_types)
    if has_exhausted_paid_type:
        available_request_types.extend(lop_types)

    return {
        "employee_group": employee_group,
        "balances": balances,
        "available_request_types": available_request_types,
        "lop_summary": {
            "days": lop_days,
            "hours": lop_hours,
            "label": f"{lop_days.normalize()} days {lop_hours.normalize()} hours",
        },
    }


def _get_first_role_user(role_id):
    from app.models import CustomUser

    return CustomUser.objects.select_related("role").filter(role_id=role_id).order_by("id").first()


def _approval_step_for_user(user):
    return {
        "approver_user": user,
        "approver_role": user.role,
    }


def _approval_step_for_role(role_id):
    role = Role.objects.filter(id=role_id).first()
    if role is None:
        return None
    return {
        "approver_user": None,
        "approver_role": role,
    }


def _get_active_leave_config(request_type):
    configs = list(
        LeaveApprovalConfig.objects.filter(
            request_type=request_type,
            is_active=True,
        ).order_by("id")
    )

    if not configs:
        return LeaveApprovalConfig.objects.create(
            request_type=request_type,
            approval_level=1,
            is_active=True,
        )

    if len(configs) > 1:
        LeaveApprovalConfig.objects.filter(
            id__in=[config.id for config in configs[1:]]
        ).update(is_active=False)

    config = configs[0]
    if config.approval_level < 1:
        config.approval_level = 1
        config.save(update_fields=["approval_level"])

    return config


def _would_exceed_consecutive_leave_limit(user, leave_request_type, start_date, end_date):
    limit = leave_request_type.consecutive_limit
    if not limit or leave_request_type.unit != LeaveRequestType.UNIT_DAYS:
        return False

    adjacent_start = start_date - timedelta(days=1)
    adjacent_end = end_date + timedelta(days=1)
    adjacent_requests = (
        LeaveRequest.objects.filter(
            user=user,
            leave_request_type=leave_request_type,
            start_date__lte=adjacent_end,
            end_date__gte=adjacent_start,
        )
        .exclude(final_status=LeaveRequest.STATUS_REJECTED)
        .order_by("start_date", "end_date")
    )

    merged_start = start_date
    merged_end = end_date
    for leave_request in adjacent_requests:
        if leave_request.end_date < merged_start - timedelta(days=1):
            continue
        if leave_request.start_date > merged_end + timedelta(days=1):
            continue
        merged_start = min(merged_start, leave_request.start_date)
        merged_end = max(merged_end, leave_request.end_date)

    consecutive_days = (merged_end - merged_start).days + 1
    return consecutive_days > limit


def _validate_consecutive_leave_limit(user, leave_request_type, start_date, end_date):
    if _would_exceed_consecutive_leave_limit(user, leave_request_type, start_date, end_date):
        raise serializers.ValidationError(
            f"{leave_request_type.name} exceeds the allowed consecutive limit. Please request LOP."
        )


def _month_range(day):
    return date(day.year, day.month, 1), date(day.year, day.month, monthrange(day.year, day.month)[1])


def _iter_month_ranges(start_date, end_date):
    current = date(start_date.year, start_date.month, 1)
    stop = date(end_date.year, end_date.month, 1)
    while current <= stop:
        yield _month_range(current)
        next_month = current.month + 1
        next_year = current.year
        if next_month == 13:
            next_month = 1
            next_year += 1
        current = date(next_year, next_month, 1)


def _quantity_for_period(leave_request_type, start_date, end_date, permission_hours, period_start, period_end):
    if end_date < period_start or start_date > period_end:
        return Decimal("0")

    if leave_request_type.unit == LeaveRequestType.UNIT_HOURS:
        return permission_hours or Decimal("0")

    if leave_request_type.is_lop or leave_request_type.code == LeaveRequest.TYPE_HALF_DAY:
        return Decimal("0.5")

    overlap_start = max(start_date, period_start)
    overlap_end = min(end_date, period_end)
    return Decimal((overlap_end - overlap_start).days + 1)


def _would_exceed_monthly_leave_limit(
    user,
    leave_request_type,
    start_date,
    end_date,
    permission_hours,
):
    limit = leave_request_type.monthly_limit
    if not limit:
        return False

    for month_start, month_end in _iter_month_ranges(start_date, end_date):
        requested_quantity = _quantity_for_period(
            leave_request_type,
            start_date,
            end_date,
            permission_hours,
            month_start,
            month_end,
        )
        if requested_quantity <= 0:
            continue

        existing_requests = (
            LeaveRequest.objects.select_related("leave_request_type")
            .filter(
                user=user,
                leave_request_type=leave_request_type,
                start_date__lte=month_end,
                end_date__gte=month_start,
            )
            .exclude(final_status=LeaveRequest.STATUS_REJECTED)
        )
        used_quantity = sum(
            (
                _quantity_for_period(
                    leave_request.leave_request_type,
                    leave_request.start_date,
                    leave_request.end_date,
                    leave_request.permission_hours,
                    month_start,
                    month_end,
                )
                for leave_request in existing_requests
            ),
            Decimal("0"),
        )

        if used_quantity + requested_quantity > limit:
            return True

    return False


def _validate_monthly_leave_limit(
    user,
    leave_request_type,
    start_date,
    end_date,
    permission_hours,
):
    if _would_exceed_monthly_leave_limit(
        user,
        leave_request_type,
        start_date,
        end_date,
        permission_hours,
    ):
        raise serializers.ValidationError(
            f"{leave_request_type.name} exceeds the allowed monthly limit. Please request LOP."
        )


def _has_paid_rule_overage_for_lop(user, lop_leave_type, start_date, end_date, permission_hours):
    employee_group = _get_employee_group_for_user(user)
    paid_leave_types = LeaveRequestType.objects.filter(
        employee_group=employee_group,
        unit=lop_leave_type.unit,
        is_active=True,
        is_lop=False,
    )

    for paid_leave_type in paid_leave_types:
        if _would_exceed_monthly_leave_limit(
            user,
            paid_leave_type,
            start_date,
            end_date,
            permission_hours,
        ):
            return True

        if _would_exceed_consecutive_leave_limit(
            user,
            paid_leave_type,
            start_date,
            end_date,
        ):
            return True

    return False


def _build_leave_approval_chain(user, approval_level):
    if user.role_id == 4:
        cto = _get_first_role_user(5)
        return [_approval_step_for_user(cto)] if cto is not None else []

    if user.role_id == 5:
        hr_step = _approval_step_for_role(4)
        return [hr_step] if hr_step is not None else []

    approvers = []

    if user.role_id == 3:
        cto = _get_first_role_user(5)
        if cto is not None:
            approvers.append(_approval_step_for_user(cto))
        hr_step = _approval_step_for_role(4)
        if hr_step is not None:
            approvers.append(hr_step)
        return approvers[:approval_level]

    seen_user_ids = {user.id}
    for manager in get_reporting_chain(user):
        if manager.id in seen_user_ids:
            continue
        if manager.role_id not in [2, 3]:
            continue
        approvers.append(_approval_step_for_user(manager))
        seen_user_ids.add(manager.id)
        if len(approvers) >= approval_level:
            return approvers

    if len(approvers) < approval_level:
        hr_step = _approval_step_for_role(4)
        if hr_step is not None:
            approvers.append(hr_step)

    return approvers[:approval_level]


def _can_user_approve_step(user, leave_request, step):
    if step.approver_user_id is not None:
        return step.approver_user_id == user.id

    if getattr(user, "role_id", None) != step.approver_role_id:
        return False

    if step.approver_role_id == 4:
        return is_hr(user)

    matching_reporting_users = [
        manager
        for manager in get_reporting_chain(leave_request.user)
        if manager.role_id == step.approver_role_id
    ]
    return any(manager.id == user.id for manager in matching_reporting_users)


class HolidaySerializer(serializers.ModelSerializer):
    class Meta:
        model = Holiday
        fields = ["id", "name", "date"]

    def create(self, validated_data):
        validated_data["created_by"] = self.context["request"].user
        return super().create(validated_data)


class HolidayGetSerializer(serializers.ModelSerializer):
    created_by = serializers.CharField(source="created_by.username", read_only=True)

    class Meta:
        model = Holiday
        fields = ["id", "name", "date", "created_by"]


class LeaveRequestTypeSerializer(serializers.ModelSerializer):
    id = serializers.IntegerField(required=False)
    code = serializers.CharField(required=False, allow_blank=True)
    unit = serializers.ChoiceField(choices=LeaveRequestType.UNIT_CHOICES)
    employee_group = serializers.ChoiceField(
        choices=LeaveRequestType.EMPLOYEE_GROUP_CHOICES,
        default=LeaveRequestType.GROUP_REGULAR,
    )
    allowance = serializers.DecimalField(max_digits=6, decimal_places=2, min_value=Decimal("0.01"))
    monthly_limit = serializers.DecimalField(
        max_digits=5,
        decimal_places=2,
        required=False,
        min_value=Decimal("0"),
        default=Decimal("0"),
    )
    consecutive_limit = serializers.IntegerField(required=False, min_value=0, default=0)

    class Meta:
        model = LeaveRequestType
        fields = [
            "id",
            "name",
            "code",
            "unit",
            "allowance",
            "monthly_limit",
            "consecutive_limit",
            "employee_group",
            "is_active",
            "is_lop",
        ]
        extra_kwargs = {
            "code": {"required": False, "allow_blank": True},
            "is_active": {"required": False},
            "is_lop": {"required": False},
        }
        validators = []

    def validate(self, data):
        code = data.get("code")
        if code:
            data["code"] = slugify(str(code)).replace("-", "_")
        elif self.instance is None:
            data["code"] = slugify(str(data.get("name", ""))).replace("-", "_")
        else:
            data["code"] = self.instance.code

        if not data.get("code"):
            raise serializers.ValidationError("code could not be generated from the leave type name")

        employee_group = data.get(
            "employee_group",
            getattr(self.instance, "employee_group", LeaveRequestType.GROUP_REGULAR),
        )
        queryset = LeaveRequestType.objects.filter(
            code=data["code"],
            employee_group=employee_group,
        )
        if self.instance is not None:
            queryset = queryset.exclude(id=self.instance.id)

        if queryset.exists():
            raise serializers.ValidationError(
                "A leave request type with this code already exists for this employee group"
            )

        return data

    def create(self, validated_data):
        leave_request_type = LeaveRequestType.objects.create(**validated_data)
        LeaveApprovalConfig.objects.get_or_create(
            request_type=leave_request_type.code,
            defaults={
                "approval_level": 1,
                "is_active": True,
            },
        )
        return leave_request_type

    def update(self, instance, validated_data):
        for field, value in validated_data.items():
            setattr(instance, field, value)
        instance.save()
        return instance


class LeaveApprovalConfigSerializer(serializers.Serializer):
    request_type = serializers.CharField()
    approval_level = serializers.IntegerField(min_value=1)

    def validate_approval_level(self, value):
        if value > 3:
            raise serializers.ValidationError(
                "approval_level cannot be more than 3 for leave approvals"
            )
        return value

    def validate(self, data):
        request_type = slugify(str(data["request_type"])).replace("-", "_")
        if not LeaveRequestType.objects.filter(code=request_type, is_active=True).exists():
            raise serializers.ValidationError(
                "An active leave request type with the provided request_type was not found"
            )
        data["request_type"] = request_type
        return data

    def save(self):
        request_type = self.validated_data["request_type"]
        config, _ = LeaveApprovalConfig.objects.update_or_create(
            request_type=request_type,
            defaults={
                "approval_level": self.validated_data["approval_level"],
                "is_active": True,
            },
        )

        return config


class LeaveApprovalConfigGetSerializer(serializers.ModelSerializer):
    request_type = serializers.SerializerMethodField()
    approval_flow = serializers.SerializerMethodField()

    class Meta:
        model = LeaveApprovalConfig
        fields = [
            "id",
            "request_type",
            "approval_level",
            "approval_flow",
            "is_active",
        ]

    def get_request_type(self, obj):
        request_type = LeaveRequestType.objects.filter(code=obj.request_type).order_by("employee_group").first()
        if request_type is None:
            return obj.request_type
        return request_type.name

    def get_approval_flow(self, obj):
        return "User mapping based"


class LeaveRequestSerializer(serializers.Serializer):
    leave_type = serializers.CharField()
    start_date = serializers.DateField()
    end_date = serializers.DateField(required=False, allow_null=True)
    permission_hours = serializers.DecimalField(
        max_digits=3,
        decimal_places=1,
        required=False,
        allow_null=True,
    )
    reason = serializers.CharField()

    def _get_leave_request_type(self, user, value):
        employee_group = _get_employee_group_for_user(user)
        queryset = LeaveRequestType.objects.filter(
            employee_group=employee_group,
            is_active=True,
        )

        leave_request_type = None
        if str(value).isdigit():
            leave_request_type = queryset.filter(id=value).first()
        if leave_request_type is None:
            leave_request_type = queryset.filter(code=slugify(str(value)).replace("-", "_")).first()

        if leave_request_type is None:
            group_label = "intern" if employee_group == LeaveRequestType.GROUP_INTERN else "regular"
            raise serializers.ValidationError(
                f"No active leave request type exists for {group_label} users"
            )

        return leave_request_type

    def validate(self, data):
        user = self.context["user"]
        today = get_office_today()
        leave_request_type = self._get_leave_request_type(user, data["leave_type"])
        if data.get("end_date") is None:
            data["end_date"] = data["start_date"]

        balance_payload = get_leave_balance_payload(user)
        balance_by_code = {
            item["code"]: item
            for item in balance_payload["balances"]
        }

        if data["start_date"] < today:
            raise serializers.ValidationError("Leave requests cannot be created for past dates")

        if data["end_date"] < data["start_date"]:
            raise serializers.ValidationError("end_date cannot be earlier than start_date")

        if leave_request_type.unit == LeaveRequestType.UNIT_HOURS:
            if data["end_date"] != data["start_date"]:
                raise serializers.ValidationError("Hourly leave must be requested for a single date")

            permission_hours = data.get("permission_hours")
            if permission_hours is None and leave_request_type.is_lop:
                permission_hours = Decimal("0.5")
                data["permission_hours"] = permission_hours
            elif permission_hours is None:
                raise serializers.ValidationError("permission_hours is required for hourly leave requests")

            if permission_hours < Decimal("0.5"):
                raise serializers.ValidationError("permission_hours must be at least 0.5")

            if not leave_request_type.is_lop and permission_hours > leave_request_type.allowance:
                raise serializers.ValidationError(
                    f"permission_hours cannot be more than {leave_request_type.allowance} hours"
                )
        elif data.get("permission_hours") not in [None, "", 0]:
                raise serializers.ValidationError("permission_hours is allowed only for hourly leave requests")

        if leave_request_type.unit == LeaveRequestType.UNIT_HOURS:
            requested_quantity = data.get("permission_hours")
        elif leave_request_type.is_lop:
            requested_quantity = Decimal("0.5")
        elif leave_request_type.code == LeaveRequest.TYPE_HALF_DAY:
            requested_quantity = Decimal("0.5")
        else:
            requested_quantity = Decimal((data["end_date"] - data["start_date"]).days + 1)
        selected_balance = balance_by_code.get(leave_request_type.code)
        has_exhausted_paid_type = any(
            item["remaining"] <= 0
            for item in balance_payload["balances"]
            if not item["is_lop"]
        )
        has_paid_rule_overage_for_lop = _has_paid_rule_overage_for_lop(
            user,
            leave_request_type,
            data["start_date"],
            data["end_date"],
            data.get("permission_hours"),
        ) if leave_request_type.is_lop else False

        if leave_request_type.is_lop:
            if not has_exhausted_paid_type and not has_paid_rule_overage_for_lop:
                raise serializers.ValidationError(
                    "LOP can be requested only after a paid leave limit is exhausted or exceeded"
                )
        elif selected_balance is None or requested_quantity > selected_balance["remaining"]:
            raise serializers.ValidationError(
                "This leave request exceeds the available limit. Please request LOP."
            )

        overlapping = LeaveRequest.objects.filter(user=user).filter(
            Q(start_date__lte=data["end_date"]) & Q(end_date__gte=data["start_date"])
        ).exclude(final_status=LeaveRequest.STATUS_REJECTED)

        if overlapping.exists():
            raise serializers.ValidationError(
                "You already have a leave request overlapping this date range"
            )

        _validate_consecutive_leave_limit(
            user,
            leave_request_type,
            data["start_date"],
            data["end_date"],
        )
        _validate_monthly_leave_limit(
            user,
            leave_request_type,
            data["start_date"],
            data["end_date"],
            data.get("permission_hours"),
        )

        config = _get_active_leave_config(leave_request_type.code)
        approval_chain = _build_leave_approval_chain(user, config.approval_level)
        if not approval_chain:
            raise serializers.ValidationError(
                "No approvers could be derived from the user's mapping for this leave request"
            )

        data["config"] = config
        data["approval_chain"] = approval_chain
        data["leave_request_type"] = leave_request_type
        data["leave_type"] = leave_request_type.code
        return data

    def create(self, validated_data):
        user = self.context["user"]
        config = validated_data["config"]
        approval_chain = validated_data["approval_chain"]

        leave_request = LeaveRequest.objects.create(
            user=user,
            config=config,
            leave_request_type=validated_data["leave_request_type"],
            request_type=validated_data["leave_type"],
            leave_type=validated_data["leave_type"],
            start_date=validated_data["start_date"],
            end_date=validated_data["end_date"],
            permission_hours=validated_data.get("permission_hours"),
            reason=validated_data["reason"],
            final_status=LeaveRequest.STATUS_PENDING,
        )

        for index, approval_step in enumerate(approval_chain, start=1):
            LeaveRequestApprovalStep.objects.create(
                leave_request=leave_request,
                step_number=index,
                approver_role=approval_step["approver_role"],
                approver_user=approval_step["approver_user"],
            )

        return leave_request


class LeaveApprovalSerializer(serializers.Serializer):
    id = serializers.IntegerField()
    decision = serializers.ChoiceField(
        choices=[LeaveRequest.STATUS_APPROVED, LeaveRequest.STATUS_REJECTED]
    )
    rejection_reason = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=500,
    )

    def validate(self, data):
        request_user = self.context["user"]

        try:
            leave_request = LeaveRequest.objects.select_related("user").prefetch_related(
                "approval_steps__approver_role"
            ).get(id=data["id"])
        except LeaveRequest.DoesNotExist:
            raise serializers.ValidationError("Leave request with the provided id was not found")

        if leave_request.final_status in [
            LeaveRequest.STATUS_APPROVED,
            LeaveRequest.STATUS_REJECTED,
        ]:
            raise serializers.ValidationError("This leave request is already closed")

        if data["decision"] == LeaveRequest.STATUS_REJECTED and not data.get("rejection_reason", "").strip():
            raise serializers.ValidationError("rejection_reason is required when rejecting")

        current_step = leave_request.approval_steps.filter(
            status=LeaveRequestApprovalStep.STATUS_PENDING
        ).order_by("step_number").first()
        if current_step is None:
            raise serializers.ValidationError("This leave request has no pending approval steps")

        if not _can_user_approve_step(request_user, leave_request, current_step):
            raise serializers.ValidationError(
                "You do not have permission to approve this leave request"
            )

        data["leave_request"] = leave_request
        data["current_step"] = current_step
        return data

    def save(self):
        leave_request = self.validated_data["leave_request"]
        current_step = self.validated_data["current_step"]
        decision = self.validated_data["decision"]
        rejection_reason = self.validated_data.get("rejection_reason", "").strip()
        request_user = self.context["user"]

        current_step.status = decision
        current_step.action_by = request_user
        current_step.acted_at = timezone.now()
        current_step.rejection_reason = (
            rejection_reason if decision == LeaveRequest.STATUS_REJECTED else ""
        )
        current_step.save(
            update_fields=["status", "action_by", "acted_at", "rejection_reason"]
        )

        if decision == LeaveRequest.STATUS_REJECTED:
            leave_request.final_status = LeaveRequest.STATUS_REJECTED
            leave_request.rejection_reason = rejection_reason
        elif not leave_request.approval_steps.filter(
            status=LeaveRequestApprovalStep.STATUS_PENDING
        ).exists():
            leave_request.final_status = LeaveRequest.STATUS_APPROVED
            leave_request.rejection_reason = ""
        else:
            leave_request.final_status = LeaveRequest.STATUS_PENDING
            leave_request.rejection_reason = ""

        leave_request.save(update_fields=["final_status", "rejection_reason", "updated_at"])
        return leave_request


class LeaveRequestGetSerializer(serializers.ModelSerializer):
    no = serializers.SerializerMethodField()
    username = serializers.CharField(source="user.username", read_only=True)
    role = serializers.CharField(source="user.role.designation", read_only=True)
    leave_type = serializers.SerializerMethodField()
    duration = serializers.SerializerMethodField()
    status = serializers.CharField(source="final_status", read_only=True)
    requested_on = serializers.SerializerMethodField()
    current_approver_role = serializers.SerializerMethodField()
    current_approver = serializers.SerializerMethodField()
    _request_id = serializers.IntegerField(source="id", read_only=True)
    _can_approve = serializers.SerializerMethodField()

    class Meta:
        model = LeaveRequest
        fields = [
            "no",
            "username",
            "role",
            "leave_type",
            "start_date",
            "end_date",
            "duration",
            "reason",
            "status",
            "rejection_reason",
            "requested_on",
            "current_approver_role",
            "current_approver",
            "_request_id",
            "_can_approve",
        ]

    def get_no(self, obj):
        return obj.id

    def get_leave_type(self, obj):
        if obj.leave_request_type_id:
            return obj.leave_request_type.name
        return obj.leave_type.replace("_", " ").title()

    def get_duration(self, obj):
        if obj.leave_request_type_id and obj.leave_request_type.unit == LeaveRequestType.UNIT_HOURS:
            hours = obj.permission_hours
            if hours is None:
                return None
            hour_text = "hour" if hours == 1 else "hours"
            return f"{hours} {hour_text}"

        if obj.leave_request_type_id and obj.leave_request_type.is_lop:
            return "0.5 day"

        if obj.leave_type == LeaveRequest.TYPE_HALF_DAY:
            return "4 hours"

        total_days = (obj.end_date - obj.start_date).days + 1
        day_text = "day" if total_days == 1 else "days"
        return f"{total_days} {day_text}"

    def get_requested_on(self, obj):
        created_at = obj.created_at
        if created_at is None:
            return None
        return timezone.localtime(created_at).date()

    def get_current_approver_role(self, obj):
        current_step = obj.approval_steps.filter(
            status=LeaveRequestApprovalStep.STATUS_PENDING
        ).order_by("step_number").first()
        if current_step is None:
            return None
        return current_step.approver_role.designation

    def get_current_approver(self, obj):
        current_step = obj.approval_steps.filter(
            status=LeaveRequestApprovalStep.STATUS_PENDING
        ).order_by("step_number").first()
        if current_step is None:
            return None

        if current_step.approver_user is not None:
            return current_step.approver_user.username

        if current_step.approver_role_id == 4:
            return "HR"

        return current_step.approver_role.designation

    def get__can_approve(self, obj):
        user = self.context.get("user")
        if user is None:
            return False

        current_step = obj.approval_steps.filter(
            status=LeaveRequestApprovalStep.STATUS_PENDING
        ).order_by("step_number").first()
        if current_step is None:
            return False

        return _can_user_approve_step(user, obj, current_step)


class AttendanceCalendarSerializer(serializers.Serializer):
    month = serializers.CharField(required=False)

    def validate_month(self, value):
        try:
            year, month = [int(part) for part in value.split("-", 1)]
            date(year, month, 1)
        except (TypeError, ValueError):
            raise serializers.ValidationError("month must be in YYYY-MM format")
        return value

    def build_calendar(self, users):
        today = self.context["today"]
        month_value = self.validated_data.get("month") or today.strftime("%Y-%m")
        year, month = [int(part) for part in month_value.split("-", 1)]
        month_start = date(year, month, 1)
        month_end = date(year, month, monthrange(year, month)[1])

        user_list = list(users)
        user_ids = [user.id for user in user_list]
        clock_entries = ClockEntry.objects.select_related("user").filter(
            user_id__in=user_ids,
            work_date__gte=month_start,
            work_date__lte=month_end,
        )
        holidays = Holiday.objects.filter(date__gte=month_start, date__lte=month_end)
        leave_requests = LeaveRequest.objects.select_related("user", "leave_request_type").filter(
            user_id__in=user_ids,
            start_date__lte=month_end,
            end_date__gte=month_start,
        ).exclude(final_status=LeaveRequest.STATUS_REJECTED)

        holidays_by_date = {holiday.date: holiday for holiday in holidays}
        clock_by_user_date = {(entry.user_id, entry.work_date): entry for entry in clock_entries}
        leave_by_user_date = {}

        for leave_request in leave_requests:
            current = max(leave_request.start_date, month_start)
            stop = min(leave_request.end_date, month_end)
            while current <= stop:
                leave_by_user_date[(leave_request.user_id, current)] = leave_request
                current += timedelta(days=1)

        days = []
        current = month_start
        while current <= month_end:
            events = []
            holiday = holidays_by_date.get(current)
            if holiday is not None:
                events.append(
                    {
                        "type": "holiday",
                        "label": holiday.name,
                    }
                )

            for user in user_list:
                leave_request = leave_by_user_date.get((user.id, current))
                if leave_request is not None:
                    leave_label = (
                        leave_request.leave_request_type.name
                        if leave_request.leave_request_type_id
                        else "leave"
                    )
                    if leave_request.leave_type == LeaveRequest.TYPE_HALF_DAY:
                        leave_label = "half-day leave"
                    elif leave_request.leave_type == LeaveRequest.TYPE_WFH:
                        leave_label = "WFH"
                    elif (
                        leave_request.leave_request_type_id
                        and leave_request.leave_request_type.unit == LeaveRequestType.UNIT_HOURS
                    ) or leave_request.leave_type == LeaveRequest.TYPE_PERMISSION:
                        hours = leave_request.permission_hours
                        leave_label = f"{leave_label} ({hours} hour{'s' if hours != 1 else ''})"

                    events.append(
                        {
                            "type": "leave",
                            "user_id": user.id,
                            "username": user.username,
                            "label": f"{user.username} on {leave_label}",
                            "status": leave_request.final_status,
                            "leave_type": leave_request.leave_type,
                            "permission_hours": leave_request.permission_hours,
                        }
                    )
                    continue

                if holiday is not None:
                    continue

                if current > today:
                    continue

                entry = clock_by_user_date.get((user.id, current))
                if entry is None:
                    events.append(
                        {
                            "type": "attendance",
                            "user_id": user.id,
                            "username": user.username,
                            "label": f"{user.username} absent",
                            "attendance": "absent",
                        }
                    )
                else:
                    events.append(
                        {
                            "type": "attendance",
                            "user_id": user.id,
                            "username": user.username,
                            "label": f"{user.username} {entry.attendance()}",
                            "attendance": entry.attendance(),
                            "status": entry.arrival_status(),
                        }
                    )

            days.append(
                {
                    "date": current.isoformat(),
                    "events": events,
                }
            )
            current += timedelta(days=1)

        return {
            "month": month_value,
            "users": [
                {
                    "id": user.id,
                    "username": user.username,
                    "role": getattr(getattr(user, "role", None), "designation", None),
                }
                for user in user_list
            ],
            "days": days,
        }
