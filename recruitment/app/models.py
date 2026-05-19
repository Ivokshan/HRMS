from datetime import timedelta

from django.conf import settings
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


class RecruitmentUser(AbstractUser):
    role = models.ForeignKey(
        "app.Role",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
    )
    candidate = models.ForeignKey(
        "app.SourceAndScreen",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    manager = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="team_members",
    )
    tech_lead = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="direct_reports",
    )
    reports_to = models.ForeignKey(
        "self",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reportees",
    )

    class Meta:
        managed = False
        db_table = "users_customuser"

    def __str__(self):
        return self.username


class TeamType(models.Model):
    team_type = models.CharField(unique=True, max_length=255)

    class Meta:
        managed = False
        db_table = "recruitment_teamtype"

    def __str__(self):
        return self.team_type


class EmployeeTypeRec(models.Model):
    employee_type = models.CharField(blank=True, unique=True, max_length=255)

    class Meta:
        managed = False
        db_table = "recruitment_employeetyperec"

    def __str__(self):
        return self.employee_type


class Priority(models.Model):
    employee_priority = models.CharField(null=True, unique=True, max_length=255)

    class Meta:
        managed = False
        db_table = "recruitment_priority"

    def __str__(self):
        return self.employee_priority


class Source(models.Model):
    source = models.CharField(max_length=19, blank=True)

    class Meta:
        managed = False
        db_table = "recruitment_source"

    def __str__(self):
        return self.source


class ScreeningStatus(models.Model):
    screen_status = models.CharField(max_length=19, blank=True)

    class Meta:
        managed = False
        db_table = "recruitment_screeningstatus"

    def __str__(self):
        return self.screen_status


class StaffRequest(models.Model):
    JOB_STATUS_CHOICES = [
        ("open", "Open"),
        ("closed", "Closed"),
    ]
    CTO_APPROVAL_CHOICES = [
        (1, "Approved"),
        (2, "Rejected"),
        (3, "Pending"),
    ]

    team_type = models.ForeignKey(
        TeamType,
        on_delete=models.CASCADE,
        related_name="team_types",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="custom_users",
    )
    employee_type = models.ForeignKey(
        EmployeeTypeRec,
        on_delete=models.CASCADE,
        related_name="employee_type_recs",
    )
    job_id = models.CharField(unique=True, max_length=10)
    project_name = models.CharField(max_length=255)
    employee_role = models.CharField(max_length=255)
    key_skill = models.CharField(max_length=255)
    rejection_reason = models.CharField(max_length=500, blank=True, default="")
    job_status = models.CharField(
        max_length=100,
        choices=JOB_STATUS_CHOICES,
        default="open",
    )
    cto_approval = models.IntegerField(
        choices=CTO_APPROVAL_CHOICES,
        default=3,
    )
    requested_date = models.DateField(auto_now=True)
    start_date = models.DateField()
    closed_at = models.DateTimeField(null=True, blank=True)
    experience = models.IntegerField()
    no_of_position = models.IntegerField(default=1)

    class Meta:
        managed = False
        db_table = "recruitment_staffrequest"

    def __str__(self):
        return self.job_id

    def refresh_job_status(self):
        hired_count = self.job_ids.filter(screening_status_id=2).count()

        if hired_count >= self.no_of_position:
            self.job_status = "closed"
            if self.closed_at is None:
                self.closed_at = timezone.now()
        else:
            self.job_status = "open"
            self.closed_at = None

        self.save(update_fields=["job_status", "closed_at"])

    @classmethod
    def delete_expired_closed_requests(cls):
        expiry_cutoff = timezone.now() - timedelta(days=7)
        cls.objects.filter(
            job_status="closed",
            closed_at__isnull=False,
            closed_at__lte=expiry_cutoff,
        ).delete()


class SourceAndScreen(models.Model):
    SOURCE_CHOICES = [
        ("screening", "Screening"),
        ("to_be_interviewed", "To be interviewed"),
        ("rejected", "Rejected"),
        ("interviewed", "Interviewed"),
    ]

    job_id = models.ForeignKey(
        StaffRequest,
        on_delete=models.CASCADE,
        related_name="job_ids",
    )
    screening_status = models.ForeignKey(
        ScreeningStatus,
        on_delete=models.CASCADE,
        related_name="sourceandscreen_screen_status",
        default=1,
    )
    candidate_name = models.CharField(max_length=253)
    actions = models.CharField(
        max_length=91,
        choices=SOURCE_CHOICES,
        default="screening",
    )
    email_id = models.CharField(unique=True, max_length=253)
    mobile_no = models.IntegerField(unique=True)
    cv = models.FileField(upload_to="cv/")

    class Meta:
        managed = False
        db_table = "recruitment_sourceandscreen"

    def __str__(self):
        return self.candidate_name


class Screening(models.Model):
    source_screen = models.ForeignKey(
        SourceAndScreen,
        on_delete=models.CASCADE,
        related_name="source_screens",
    )
    source = models.ForeignKey(
        Source,
        on_delete=models.CASCADE,
        related_name="candidate_source",
    )
    interviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="interviews",
    )
    total_experience = models.IntegerField()
    relevent_experience = models.IntegerField()
    current_ctc = models.IntegerField()
    expected_ctc = models.IntegerField()
    lead_team = models.IntegerField()
    current_employer = models.CharField(max_length=100)
    location = models.CharField(max_length=100)
    rejection_reason = models.CharField(max_length=500, blank=True, default="")
    interview_availability = models.DateField()
    year_of_passing = models.DateField()

    class Meta:
        managed = False
        db_table = "recruitment_screening"

    def __str__(self):
        return str(self.source_screen)


class Feedback(models.Model):
    RATING_CHOICES = [
        (1, "Poor"),
        (2, "Fair"),
        (3, "Average"),
        (4, "Good"),
        (5, "Excellent"),
    ]

    candidate = models.ForeignKey(
        SourceAndScreen,
        on_delete=models.CASCADE,
        related_name="feedbacks",
        null=True,
        blank=True,
    )
    professionalism = models.IntegerField(choices=RATING_CHOICES, null=True, blank=True)
    technical_skills = models.IntegerField(choices=RATING_CHOICES, null=True, blank=True)
    level_of_interest = models.IntegerField(choices=RATING_CHOICES, null=True, blank=True)
    learning_ability = models.IntegerField(choices=RATING_CHOICES, null=True, blank=True)
    confidence = models.IntegerField(choices=RATING_CHOICES, null=True, blank=True)
    attitude = models.IntegerField(choices=RATING_CHOICES, null=True, blank=True)
    communication = models.IntegerField(choices=RATING_CHOICES, null=True, blank=True)
    rejection_reason = models.CharField(max_length=500, blank=True, default="")

    class Meta:
        managed = False
        db_table = "recruitment_feedback"

    def __str__(self):
        return str(self.candidate)


class RecruitmentDetails(models.Model):
    candidate = models.ForeignKey(
        SourceAndScreen,
        on_delete=models.CASCADE,
        related_name="candidates",
        null=True,
        blank=True,
    )
    payslip_verification = models.BooleanField(default=False)
    offer_letter = models.BooleanField(default=False)
    onboarding = models.BooleanField(default=False)
    asset_request = models.BooleanField(default=False)
    offer_letter_position = models.CharField(max_length=255, null=True, blank=True)
    offer_letter_amount_per_annum = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        null=True,
        blank=True,
    )
    offer_letter_joining_date = models.DateField(null=True, blank=True)
    offer_letter_deadline = models.DateField(null=True, blank=True)
    offer_letter_file = models.FileField(
        upload_to="offer_letters/",
        null=True,
        blank=True,
    )
    offer_letter_generated_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        managed = False
        db_table = "recruitment_recruitmentdetails"

    def save(self, *args, **kwargs):
        self.offer_letter = bool(self.offer_letter_file)
        if not self.offer_letter:
            self.offer_letter_generated_at = None
        super().save(*args, **kwargs)
