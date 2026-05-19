from decimal import Decimal

from django.db import models


class Holiday(models.Model):
    name = models.CharField(max_length=255)
    date = models.DateField(unique=True)
    created_by = models.ForeignKey(
        "app.CustomUser",
        on_delete=models.PROTECT,
        related_name="created_holidays",
    )

    class Meta:
        ordering = ["date", "name"]

    def __str__(self):
        return f"{self.date} | {self.name}"


class LeaveRequestType(models.Model):
    UNIT_DAYS = "days"
    UNIT_HOURS = "hours"
    GROUP_REGULAR = "regular"
    GROUP_INTERN = "intern"

    UNIT_CHOICES = [
        (UNIT_DAYS, "Days"),
        (UNIT_HOURS, "Hours"),
    ]
    EMPLOYEE_GROUP_CHOICES = [
        (GROUP_REGULAR, "Regular"),
        (GROUP_INTERN, "Intern"),
    ]

    name = models.CharField(max_length=100)
    code = models.SlugField(max_length=120)
    unit = models.CharField(max_length=10, choices=UNIT_CHOICES)
    employee_group = models.CharField(
        max_length=20,
        choices=EMPLOYEE_GROUP_CHOICES,
        default=GROUP_REGULAR,
    )
    allowance = models.DecimalField(max_digits=6, decimal_places=2)
    monthly_limit = models.DecimalField(max_digits=5, decimal_places=2, default=0)
    consecutive_limit = models.PositiveIntegerField(default=0)
    is_active = models.BooleanField(default=True)
    is_lop = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["employee_group", "name"]
        constraints = [
            models.UniqueConstraint(
                fields=["code", "employee_group"],
                name="unique_leave_request_type_code_per_group",
            )
        ]

    def __str__(self):
        category = "LOP" if self.is_lop else "Paid"
        consecutive = (
            f" | max {self.consecutive_limit} consecutive"
            if self.consecutive_limit
            else ""
        )
        monthly = f" | max {self.monthly_limit} monthly" if self.monthly_limit else ""
        return (
            f"{self.name} | {self.allowance} {self.unit} | "
            f"{self.employee_group} | {category}{consecutive}{monthly}"
        )


class LeaveApprovalConfig(models.Model):
    request_type = models.CharField(max_length=120)
    approval_level = models.PositiveIntegerField()
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ["request_type", "approval_level"]
        constraints = [
            models.UniqueConstraint(
                fields=["request_type"],
                name="unique_leave_approval_config_per_request_type",
            )
        ]

    def __str__(self):
        return f"{self.request_type} | level {self.approval_level}"


class LeaveRequest(models.Model):
    TYPE_FULL_DAY = "full_day"
    TYPE_HALF_DAY = "half_day"
    TYPE_WFH = "wfh"
    TYPE_PERMISSION = "permission"

    STATUS_PENDING = "pending"
    STATUS_APPROVED = "approved"
    STATUS_REJECTED = "rejected"

    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending"),
        (STATUS_APPROVED, "Approved"),
        (STATUS_REJECTED, "Rejected"),
    ]

    user = models.ForeignKey(
        "app.CustomUser",
        on_delete=models.CASCADE,
        related_name="leave_requests",
    )
    config = models.ForeignKey(
        LeaveApprovalConfig,
        on_delete=models.PROTECT,
        related_name="leave_requests",
    )
    leave_request_type = models.ForeignKey(
        LeaveRequestType,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="leave_requests",
    )
    request_type = models.CharField(max_length=120, default=TYPE_FULL_DAY)
    leave_type = models.CharField(max_length=120, default=TYPE_FULL_DAY)
    reason = models.TextField()
    rejection_reason = models.CharField(max_length=500, blank=True, default="")
    final_status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_PENDING,
    )
    start_date = models.DateField()
    end_date = models.DateField()
    permission_hours = models.DecimalField(
        max_digits=3,
        decimal_places=1,
        null=True,
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-start_date", "-created_at"]

    def __str__(self):
        return f"{self.user.username} | {self.start_date} - {self.end_date}"

    def get_duration_days(self):
        if (
            self.leave_request_type_id
            and self.leave_request_type.unit == LeaveRequestType.UNIT_HOURS
        ):
            return Decimal("0")
        if self.leave_request_type_id and self.leave_request_type.is_lop:
            return Decimal("0.5")
        if self.leave_type == self.TYPE_HALF_DAY:
            return Decimal("0.5")
        if self.leave_type == self.TYPE_PERMISSION:
            return Decimal("0")
        return Decimal((self.end_date - self.start_date).days + 1)


class LeaveRequestApprovalStep(models.Model):
    STATUS_PENDING = "pending"
    STATUS_APPROVED = "approved"
    STATUS_REJECTED = "rejected"

    STATUS_CHOICES = [
        (STATUS_PENDING, "Pending"),
        (STATUS_APPROVED, "Approved"),
        (STATUS_REJECTED, "Rejected"),
    ]

    leave_request = models.ForeignKey(
        LeaveRequest,
        on_delete=models.CASCADE,
        related_name="approval_steps",
    )
    approver_role = models.ForeignKey(
        "app.Role",
        on_delete=models.CASCADE,
        related_name="leave_request_approval_steps",
    )
    approver_user = models.ForeignKey(
        "app.CustomUser",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_leave_approval_steps",
    )
    action_by = models.ForeignKey(
        "app.CustomUser",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="approved_leave_steps",
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default=STATUS_PENDING,
    )
    rejection_reason = models.CharField(max_length=500, blank=True, default="")
    step_number = models.PositiveIntegerField()
    acted_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["step_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["leave_request", "step_number"],
                name="unique_leave_request_approval_step",
            )
        ]

    def __str__(self):
        approver_name = (
            self.approver_user.username
            if self.approver_user is not None
            else self.approver_role.designation
        )
        return f"{self.leave_request_id} | step {self.step_number} | {approver_name}"
