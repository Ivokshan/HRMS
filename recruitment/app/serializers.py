from rest_framework import serializers
from django.conf import settings
from .models import (
    RecruitmentUser,
    StaffRequest,
    Role,
    SourceAndScreen,
    Screening,
    Feedback,
    RecruitmentDetails,
    TeamType,
    Source,
    EmployeeTypeRec,
    Priority,
    ScreeningStatus
)


class HiringRulesMixin:
    def ensure_cto_approved(self, job, action_label):
        if int(job.cto_approval) != 1:
            raise serializers.ValidationError(
                f"CTO approval is required before {action_label}"
            )

    def ensure_open_position(self, job):
        hired_count = SourceAndScreen.objects.filter(
            job_id=job,
            screening_status_id=2,
        ).count()
        if hired_count >= job.no_of_position:
            raise serializers.ValidationError("No positions left for this job")

    def ensure_job_accepts_hiring(self, job):
        if job.job_status == "closed":
            raise serializers.ValidationError("This job is already closed")

    def ensure_job_can_hire(self, job, action_label="hiring"):
        self.ensure_job_accepts_hiring(job)
        self.ensure_cto_approved(job, action_label)
        self.ensure_open_position(job)

    def close_job_if_filled(self, job):
        job.refresh_job_status()


class CandidateStatusMixin:
    def update_candidate_status(self, candidate, status_id, rejection_reason=""):
        if status_id == 3:
            candidate.screening_status_id = 3
            candidate.actions = "rejected"
            return rejection_reason

        if status_id == 9:
            candidate.screening_status_id = 9
            candidate.actions = "to_be_interviewed"
            return ""

        if status_id == 2:
            candidate.screening_status_id = 2
            candidate.actions = "interviewed"
            return ""

        return None


class StaffRequestSerializer(serializers.ModelSerializer):
    class Meta:
        model = StaffRequest
        exclude = ["requested_date", "job_status", "cto_approval", "user"]

    def validate(self, data):
        team_type = data.get("team_type") or getattr(self.instance, "team_type", None)
        request = self.context.get("request")
        request_user = getattr(request, "user", None)
        user = request_user or getattr(self.instance, "user", None)
        employee_type = data.get("employee_type") or getattr(self.instance, "employee_type", None)

        if not team_type or not user or not employee_type:
            raise serializers.ValidationError(
                "team_type and employee_type are required"
            )

        if team_type.id > 5:
            raise serializers.ValidationError(
                "Selected team type is not supported. Please choose a valid team type"
            )

        if user.role_id == 1:
            raise serializers.ValidationError(
                "The selected user does not have permission to create a staff request"
            )
        
        if employee_type.id not in [1, 2]:
            raise serializers.ValidationError(
                "Selected employee type is invalid. Please choose Employee or Intern"
            )
        
        return data

    def create(self, validated_data):
        request = self.context.get("request")
        validated_data["user"] = request.user
        return super().create(validated_data)

    def update(self, instance, validated_data):
        validated_data.pop("user", None)
        return super().update(instance, validated_data)
    
class StaffRequestGetSerializer(serializers.ModelSerializer):
    requested_by = serializers.CharField(source="user.username", read_only=True)
    job_code = serializers.CharField(source="job_id", read_only=True)
    team = serializers.CharField(source="team_type.team_type", read_only=True)
    employment_type = serializers.CharField(source="employee_type.employee_type", read_only=True)
    role = serializers.CharField(source="employee_role", read_only=True)
    skills = serializers.CharField(source="key_skill", read_only=True)
    status = serializers.CharField(source="job_status", read_only=True)
    approval_status = serializers.CharField(source="get_cto_approval_display", read_only=True)
    openings = serializers.IntegerField(source="no_of_position", read_only=True)

    class Meta:
        model = StaffRequest
        fields = [
            "id",
            "job_code",
            "project_name",
            "team",
            "employment_type",
            "role",
            "skills",
            "requested_by",
            "start_date",
            "experience",
            "openings",
            "status",
            "approval_status",
        ]
        
class SourceAndScreenSerializer(serializers.ModelSerializer):
    
    class Meta:
        model = SourceAndScreen
        exclude = ["actions", "screening_status"]

    def validate_job_id(self, data):
        if not data:
            raise serializers.ValidationError(
                "A valid staff request must be selected for this candidate"
            )
        if data.cto_approval != 1:
            raise serializers.ValidationError(
                "CTO approval is required on the staff request before sourcing candidates"
            )
        return data

class SourceAndScreenGetSerializer(serializers.ModelSerializer):
    job_code = serializers.CharField(source="job_id.job_id", read_only=True)
    project_name = serializers.CharField(source="job_id.project_name", read_only=True)
    team = serializers.CharField(source="job_id.team_type.team_type", read_only=True)
    status = serializers.CharField(source="screening_status.screen_status", read_only=True)
    stage = serializers.CharField(source="actions", read_only=True)
    email = serializers.CharField(source="email_id", read_only=True)
    phone_number = serializers.IntegerField(source="mobile_no", read_only=True)
    resume = serializers.FileField(source="cv", read_only=True)
    approval_status = serializers.CharField(source="job_id.get_cto_approval_display", read_only=True)

    class Meta:
        model = SourceAndScreen
        fields = [
            "id",
            "candidate_name",
            "email",
            "phone_number",
            "resume",
            "job_code",
            "project_name",
            "team",
            "status",
            "stage",
            "approval_status",
        ]

    def validate(self, data):
        screening_status = data.get("screening_status")

        if screening_status:
            status_name = screening_status.screen_status.lower()

            if status_name in ["rejected", "failed"]:
                data["actions"] = "rejected"

        return data

class ScreeningSerializer(HiringRulesMixin, CandidateStatusMixin, serializers.ModelSerializer):

    decision = serializers.ChoiceField(
        choices=["pass", "reject", "hire"],
        write_only=True,
        required=False
    )
    rejection_reason = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=500,
    )

    class Meta:
        model = Screening
        fields = "__all__"

    def _apply_decision(self, candidate, decision, rejection_reason):
        status_by_decision = {
            "reject": 3,
            "pass": 9,
            "hire": 2,
        }
        status_id = status_by_decision.get(decision)
        if status_id is None:
            return None
        return self.update_candidate_status(candidate, status_id, rejection_reason)

    def validate(self, data):
        if self.instance is None and "decision" not in data:
            raise serializers.ValidationError(
                "Decision is required for screening submission"
            )
        if data.get("decision") == "reject" and not data.get("rejection_reason", "").strip():
            raise serializers.ValidationError(
                "rejection_reason is required when rejecting"
            )
        return data

    def create(self, validated_data):

        decision = validated_data.pop("decision")
        rejection_reason = validated_data.pop("rejection_reason", "").strip()
        candidate = validated_data["source_screen"]
        job = candidate.job_id

        if decision == "hire":
            self.ensure_job_can_hire(job)

        screening = super().create(validated_data)

        updated_reason = self._apply_decision(candidate, decision, rejection_reason)
        if updated_reason is not None:
            screening.rejection_reason = updated_reason

        screening.save(update_fields=["rejection_reason"])
        candidate.save()

        self.close_job_if_filled(job)

        return screening

    def update(self, instance, validated_data):
        decision = validated_data.pop("decision", None)
        rejection_reason = validated_data.pop("rejection_reason", "").strip()

        if decision == "hire":
            self.ensure_job_can_hire(instance.source_screen.job_id)

        screening = super().update(instance, validated_data)
        candidate = screening.source_screen

        updated_reason = self._apply_decision(candidate, decision, rejection_reason)
        if updated_reason is not None:
            screening.rejection_reason = updated_reason
            candidate.save()

        if decision in ["reject", "pass", "hire"]:
            screening.save(update_fields=["rejection_reason"])
        self.close_job_if_filled(candidate.job_id)        

        return screening


class ScreeningGetSerializer(serializers.ModelSerializer):
    candidate_name = serializers.CharField(source="source_screen.candidate_name", read_only=True)
    candidate_email = serializers.CharField(source="source_screen.email_id", read_only=True)
    job_code = serializers.CharField(source="source_screen.job_id.job_id", read_only=True)
    source_name = serializers.CharField(source="source.source", read_only=True)
    interviewer = serializers.CharField(source="interviewer.username", read_only=True)
    relevant_experience = serializers.IntegerField(source="relevent_experience", read_only=True)
    current_salary = serializers.IntegerField(source="current_ctc", read_only=True)
    expected_salary = serializers.IntegerField(source="expected_ctc", read_only=True)
    team_lead_experience = serializers.IntegerField(source="lead_team", read_only=True)
    graduation_date = serializers.DateField(source="year_of_passing", read_only=True)
    rejection_reason = serializers.CharField(read_only=True)

    class Meta:
        model = Screening
        fields = [
            "id",
            "candidate_name",
            "candidate_email",
            "job_code",
            "source_name",
            "interviewer",
            "total_experience",
            "relevant_experience",
            "current_salary",
            "expected_salary",
            "team_lead_experience",
            "current_employer",
            "location",
            "interview_availability",
            "graduation_date",
            "rejection_reason",
        ]

class FeedbackSerializer(HiringRulesMixin, CandidateStatusMixin, serializers.ModelSerializer):
    
    candidate_status = serializers.IntegerField(write_only=True)
    rejection_reason = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=500,
    )

    candidate_status_display = serializers.CharField(
        source="candidate.screening_status.screen_status",
        read_only=True
    )

    class Meta:
        model = Feedback
        fields = "__all__"

    def validate(self, data):
        candidate = data.get("candidate") or getattr(self.instance, "candidate", None)

        if candidate and candidate.screening_status_id == 3:
            raise serializers.ValidationError(
                "Feedback cannot be submitted because this candidate was already rejected during screening"
            )

        status_id = data.get("candidate_status")
        if status_id == 3 and not data.get("rejection_reason", "").strip():
            raise serializers.ValidationError(
                "rejection_reason is required when rejecting"
            )

        return data

    def create(self, data):
        status_id = data.get("candidate_status")
        rejection_reason = data.get("rejection_reason", "").strip()
        candidate = data.get("candidate")
        job = candidate.job_id

        if status_id == 2:
            self.ensure_job_can_hire(job)

        status_id = data.pop("candidate_status")
        feedback = super().create(data)

        candidate = feedback.candidate
        updated_reason = self.update_candidate_status(candidate, status_id, rejection_reason)
        if updated_reason is not None:
            feedback.rejection_reason = updated_reason

        feedback.save(update_fields=["rejection_reason"])
        candidate.save()

        self.close_job_if_filled(job)

        return feedback

    def update(self, instance, data):
        status_id = data.pop("candidate_status", None)
        rejection_reason = data.pop("rejection_reason", "").strip()
        candidate = instance.candidate
        job = candidate.job_id

        if status_id == 2:
            self.ensure_job_can_hire(job)

        feedback = super().update(instance, data)

        if status_id:
            updated_reason = self.update_candidate_status(candidate, status_id, rejection_reason)
            if updated_reason is not None:
                feedback.rejection_reason = updated_reason

            feedback.save(update_fields=["rejection_reason"])
            candidate.save()

            self.close_job_if_filled(job)

        return feedback


class FeedbackGetSerializer(serializers.ModelSerializer):
    candidate_name = serializers.CharField(source="candidate.candidate_name", read_only=True)
    candidate_email = serializers.CharField(source="candidate.email_id", read_only=True)
    job_code = serializers.CharField(source="candidate.job_id.job_id", read_only=True)
    status = serializers.CharField(
        source="candidate.screening_status.screen_status",
        read_only=True
    )
    interest_level = serializers.IntegerField(source="level_of_interest", read_only=True)
    rejection_reason = serializers.CharField(read_only=True)

    class Meta:
        model = Feedback
        fields = [
            "id",
            "candidate_name",
            "candidate_email",
            "job_code",
            "status",
            "professionalism",
            "technical_skills",
            "interest_level",
            "learning_ability",
            "confidence",
            "attitude",
            "communication",
            "rejection_reason",
        ]
    
class RecruitmentDetailsSerializer(serializers.ModelSerializer):

    OFFER_LETTER_MANAGED_FIELDS = [
        "offer_letter",
        "offer_letter_position",
        "offer_letter_amount_per_annum",
        "offer_letter_joining_date",
        "offer_letter_deadline",
        "offer_letter_file",
        "offer_letter_generated_at",
    ]

    class Meta:
        model=RecruitmentDetails
        fields = "__all__"
        read_only_fields = [
            "offer_letter",
            "offer_letter_position",
            "offer_letter_amount_per_annum",
            "offer_letter_joining_date",
            "offer_letter_deadline",
            "offer_letter_file",
            "offer_letter_generated_at",
        ]

    def validate(self, data):
        provided_managed_fields = [
            field_name
            for field_name in self.OFFER_LETTER_MANAGED_FIELDS
            if field_name in self.initial_data
        ]

        if provided_managed_fields:
            raise serializers.ValidationError(
                "Offer letter fields can only be updated using the separate offer letter API"
            )

        candidate = data.get("candidate") or getattr(self.instance, "candidate", None)

        if not candidate:
            raise serializers.ValidationError(
                "Candidate is required to save recruitment details"
            )

        candidate.refresh_from_db()

        if candidate.screening_status.id != 2:
            raise serializers.ValidationError(
                "Recruitment details can only be saved for a candidate in hired status"
            )

        if int(candidate.job_id.cto_approval) != 1:
            raise serializers.ValidationError(
                f"CTO approval is required before saving recruitment details. Current staff request approval status id: {candidate.job_id.cto_approval}"
            )

        return data
    
class RecruitmentDetailsGetSerializer(serializers.ModelSerializer):
    candidate_name = serializers.CharField(source="candidate.candidate_name", read_only=True)
    job_code = serializers.CharField(source="candidate.job_id.job_id", read_only=True)
    payslip_verified = serializers.BooleanField(source="payslip_verification", read_only=True)
    offer_letter_sent = serializers.BooleanField(source="offer_letter", read_only=True)
    onboarding_completed = serializers.BooleanField(source="onboarding", read_only=True)
    assets_requested = serializers.BooleanField(source="asset_request", read_only=True)
    position = serializers.CharField(source="offer_letter_position", read_only=True)
    annual_salary = serializers.DecimalField(source="offer_letter_amount_per_annum", max_digits=12, decimal_places=2, read_only=True)
    joining_date = serializers.DateField(source="offer_letter_joining_date", read_only=True)
    response_deadline = serializers.DateField(source="offer_letter_deadline", read_only=True)
    offer_letter = serializers.SerializerMethodField()

    class Meta:
        model=RecruitmentDetails
        fields = [
            "id",
            "candidate_name",
            "job_code",
            "payslip_verified",
            "offer_letter_sent",
            "onboarding_completed",
            "assets_requested",
            "position",
            "annual_salary",
            "joining_date",
            "response_deadline",
            "offer_letter",
        ]

    def get_offer_letter(self, obj):
        if not obj.offer_letter_file:
            return None

        request = self.context.get("request")
        url = obj.offer_letter_file.url
        if request is not None:
            return request.build_absolute_uri(url)
        return f"{settings.MEDIA_URL.rstrip('/')}/{obj.offer_letter_file.name}"


class OfferLetterGenerateSerializer(serializers.Serializer):
    candidate_id = serializers.IntegerField()
    position = serializers.CharField(max_length=255)
    amount_per_annum = serializers.DecimalField(max_digits=12, decimal_places=2)
    joining_date = serializers.DateField()
    deadline = serializers.DateField()

    def validate(self, data):
        candidate_id = data["candidate_id"]

        try:
            candidate = SourceAndScreen.objects.select_related(
                "job_id",
                "screening_status",
            ).get(id=candidate_id)
        except SourceAndScreen.DoesNotExist:
            raise serializers.ValidationError(
                "Candidate with the provided candidate_id was not found"
            )

        if candidate.screening_status_id != 2:
            raise serializers.ValidationError(
                "Offer letters can only be generated for hired candidates"
            )

        if int(candidate.job_id.cto_approval) != 1:
            raise serializers.ValidationError(
                "CTO approval is required before generating an offer letter"
            )

        if data["deadline"] >= data["joining_date"]:
            raise serializers.ValidationError(
                "deadline must be earlier than joining_date"
            )

        data["candidate"] = candidate
        return data

class TeamTypeSerializer(serializers.ModelSerializer):

    class Meta:
        model = TeamType
        fields = "__all__"

class TeamTypeGetSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="team_type", read_only=True)

    class Meta:
        model = TeamType
        fields = ["id", "name"]


class RoleGetSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="designation", read_only=True)

    class Meta:
        model = Role
        fields = ["id", "name"]


class EmployeeTypeRecGetSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="employee_type", read_only=True)

    class Meta:
        model = EmployeeTypeRec
        fields = ["id", "name"]


class PriorityGetSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="employee_priority", read_only=True)

    class Meta:
        model = Priority
        fields = ["id", "name"]


class ScreeningStatusGetSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="screen_status", read_only=True)

    class Meta:
        model = ScreeningStatus
        fields = ["id", "name"]

class SourceSerializer(serializers.ModelSerializer):

    class Meta:
        model = Source
        fields = "__all__"

class SourceGetSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="source", read_only=True)

    class Meta:
        model = Source
        fields = ["id", "name"]


class CtoApprovalGetSerializer(serializers.ModelSerializer):
    job_code = serializers.CharField(source="job_id", read_only=True)
    team = serializers.CharField(source="team_type.team_type", read_only=True)
    employment_type = serializers.CharField(source="employee_type.employee_type", read_only=True)
    status = serializers.CharField(source="get_cto_approval_display", read_only=True)
    rejection_reason = serializers.CharField(read_only=True)

    class Meta:
        model = StaffRequest
        fields = ["id", "job_code", "project_name", "team", "employment_type", "status", "rejection_reason"]

class CtoApprovalSerializer(serializers.Serializer):
    user_id = serializers.IntegerField(required=False)
    staff_request_id = serializers.IntegerField(required=False)
    cto_approval = serializers.IntegerField(required=False)
    rejection_reason = serializers.CharField(
        required=False,
        allow_blank=True,
        max_length=500,
    )

    def validate(self, data):
        request = self.context.get("request")
        user_id = data.get("user_id") or getattr(getattr(request, "user", None), "id", None)
        staff_request_id = data.get("staff_request_id") or getattr(self.instance, "id", None)
        approval = data.get("cto_approval")

        try:
            user = RecruitmentUser.objects.get(id=user_id)
        except RecruitmentUser.DoesNotExist:
            raise serializers.ValidationError(
                "User with the provided user_id was not found"
            )

        if user.role_id != 5:
            raise serializers.ValidationError(
                "Only a user with the CTO role can submit CTO approval"
            )

        try:
            staff_request = StaffRequest.objects.get(id=staff_request_id)
        except StaffRequest.DoesNotExist:
            raise serializers.ValidationError(
                "Staff request with the provided staff_request_id was not found"
            )

        if approval is None and self.instance is None:
            raise serializers.ValidationError(
                "cto_approval is required to create a CTO approval record"
            )

        if approval == 2 and not data.get("rejection_reason", "").strip():
            raise serializers.ValidationError(
                "rejection_reason is required when rejecting"
            )

        data["user_obj"] = user
        data["staff_request_obj"] = staff_request

        return data

    def create(self, validated_data):

        staff_request = validated_data["staff_request_obj"]
        approval = validated_data["cto_approval"]
        staff_request.cto_approval = approval
        staff_request.rejection_reason = (
            validated_data.get("rejection_reason", "").strip()
            if approval == 2
            else ""
        )
        staff_request.save(update_fields=["cto_approval", "rejection_reason"])

        return staff_request

    def update(self, instance, validated_data):
        approval = validated_data.get("cto_approval", instance.cto_approval)
        instance.cto_approval = approval
        instance.rejection_reason = (
            validated_data.get("rejection_reason", "").strip()
            if approval == 2
            else ""
        )
        instance.save(update_fields=["cto_approval", "rejection_reason"])
        return instance


class RoleSerializer(serializers.ModelSerializer):

    class Meta:
        model = Role
        fields = "__all__"


class EmployeeTypeRecSerializer(serializers.ModelSerializer):

    class Meta:
        model = EmployeeTypeRec
        fields = "__all__"


class PrioritySerializer(serializers.ModelSerializer):

    class Meta:
        model = Priority
        fields = "__all__"


class ScreeningStatusSerializer(serializers.ModelSerializer):

    class Meta:
        model = ScreeningStatus
        fields = "__all__"
