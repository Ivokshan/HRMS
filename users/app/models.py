from django.contrib.auth.models import AbstractUser
from django.db import models
from django.utils import timezone


class Role(models.Model):
    designation = models.CharField(max_length=50, unique=True)

    class Meta:
        managed = False
        db_table = "recruitment_role"

    def __str__(self):
        return self.designation


class StaffRequest(models.Model):
    job_id = models.CharField(max_length=10)
    cto_approval = models.IntegerField()
    employee_type = models.ForeignKey(
        "EmployeeTypeRec",
        on_delete=models.DO_NOTHING,
        db_column="employee_type_id",
        related_name="staff_requests",
        null=True,
        blank=True,
    )

    class Meta:
        managed = False
        db_table = "recruitment_staffrequest"


class EmployeeTypeRec(models.Model):
    employee_type = models.CharField(blank=True, unique=True, max_length=255)

    class Meta:
        managed = False
        db_table = "recruitment_employeetyperec"

    def __str__(self):
        return self.employee_type


class ScreeningStatus(models.Model):
    screen_status = models.CharField(max_length=19, blank=True)

    class Meta:
        managed = False
        db_table = "recruitment_screeningstatus"

    def __str__(self):
        return self.screen_status


class SourceAndScreen(models.Model):
    job_id = models.ForeignKey(
        StaffRequest,
        on_delete=models.DO_NOTHING,
        db_column="job_id_id",
        related_name="source_candidates",
    )
    screening_status = models.ForeignKey(
        ScreeningStatus,
        on_delete=models.DO_NOTHING,
        related_name="source_screen_statuses",
    )
    candidate_name = models.CharField(max_length=253)
    email_id = models.CharField(unique=True, max_length=253)

    class Meta:
        managed = False
        db_table = "recruitment_sourceandscreen"

    def __str__(self):
        return self.candidate_name


class RecruitmentDetails(models.Model):
    candidate = models.ForeignKey(
        SourceAndScreen,
        on_delete=models.DO_NOTHING,
        related_name="candidates",
        null=True,
        blank=True,
    )
    payslip_verification = models.BooleanField(default=False)
    offer_letter = models.BooleanField(default=False)
    onboarding = models.BooleanField(default=False)
    asset_request = models.BooleanField(default=False)

    class Meta:
        managed = False
        db_table = "recruitment_recruitmentdetails"


class CustomUser(AbstractUser):
    role = models.ForeignKey(
        Role,
        on_delete=models.DO_NOTHING,
        null=True,
        blank=True,
    )
    candidate = models.ForeignKey(
        SourceAndScreen,
        on_delete=models.DO_NOTHING,
        null=True,
        blank=True,
    )
    manager = models.ForeignKey(
        "self",
        on_delete=models.DO_NOTHING,
        null=True,
        blank=True,
        related_name="team_members",
    )
    tech_lead = models.ForeignKey(
        "self",
        on_delete=models.DO_NOTHING,
        null=True,
        blank=True,
        related_name="direct_reports",
    )
    reports_to = models.ForeignKey(
        "self",
        on_delete=models.DO_NOTHING,
        null=True,
        blank=True,
        related_name="reportees",
    )

    class Meta:
        managed = False
        db_table = "users_customuser"

    def __str__(self):
        return self.username


class PasswordResetCode(models.Model):
    user = models.ForeignKey(
        CustomUser,
        on_delete=models.DO_NOTHING,
        related_name="password_reset_codes",
    )
    code = models.CharField(max_length=6)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        managed = False
        db_table = "users_passwordresetcode"
        ordering = ["-created_at"]

    def is_expired(self):
        return self.expires_at <= timezone.now()
