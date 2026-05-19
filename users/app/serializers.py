from django.contrib.auth.password_validation import validate_password
from django.db import transaction
from django.utils import timezone
from django.utils.encoding import force_str
from django.utils.http import urlsafe_base64_decode
from rest_framework import serializers

from .models import CustomUser, PasswordResetCode, RecruitmentDetails, Role, SourceAndScreen
from .services.invitations import (
    send_password_reset_code_email,
    send_password_setup_email,
    token_generator,
)


class UserCreateSerializer(serializers.Serializer):
    candidate = serializers.IntegerField(required=False, allow_null=True)
    username = serializers.CharField()
    email = serializers.EmailField()
    role_id = serializers.IntegerField()
    tech_lead_id = serializers.IntegerField(required=False, allow_null=True)
    manager_id = serializers.IntegerField(required=False, allow_null=True)
    reports_to_id = serializers.IntegerField(required=False, allow_null=True)

    def _get_candidate(self, candidate_id):
        if candidate_id is None:
            return None

        try:
            candidate = SourceAndScreen.objects.get(id=candidate_id)
        except SourceAndScreen.DoesNotExist:
            raise serializers.ValidationError(
                "Candidate with the provided candidate id was not found"
            )

        return candidate

    def _get_first_cto(self, error_message):
        manager = CustomUser.objects.filter(role_id=5).order_by("id").first()
        if manager is None:
            raise serializers.ValidationError(error_message)
        return manager

    def _apply_role_reporting_rules(self, role, tech_lead, manager, error_message):
        if role.id == 1:
            if tech_lead is None:
                return None, manager
            return tech_lead, tech_lead.manager

        if tech_lead is not None:
            raise serializers.ValidationError(
                "Only employees can be assigned a tech lead"
            )

        if role.id == 3:
            return None, self._get_first_cto(error_message)

        if role.id in [4, 5]:
            return None, None

        return tech_lead, manager

    def _resolve_reports_to(self, role, tech_lead, manager, reports_to):
        if reports_to is not None:
            return reports_to

        if role.id == 1:
            return tech_lead

        if manager is not None:
            return manager

        return None

    def _validate_candidate_onboarding(self, candidate):
        if candidate is not None and candidate.job_id.cto_approval != 1:
            raise serializers.ValidationError(
                "The related staff request must have CTO approval before user onboarding"
            )

    def validate_username(self, value):
        queryset = CustomUser.objects.filter(username=value)
        if self.instance is not None:
            queryset = queryset.exclude(id=self.instance.id)

        if queryset.exists():
            raise serializers.ValidationError(
                "A user with this username already exists"
            )
        return value

    def validate_role_id(self, value):
        try:
            return Role.objects.get(id=value)
        except Role.DoesNotExist:
            raise serializers.ValidationError(
                "Role with the provided role_id was not found"
            )

    def validate_tech_lead_id(self, value):
        if value is None:
            return None

        try:
            tech_lead = CustomUser.objects.select_related("role", "manager").get(id=value)
        except CustomUser.DoesNotExist:
            raise serializers.ValidationError(
                "Tech lead with the provided tech_lead_id was not found"
            )

        if tech_lead.role_id != 2:
            raise serializers.ValidationError(
                "Selected tech_lead_id must belong to a Tech Lead"
            )

        return tech_lead

    def validate_manager_id(self, value):
        if value is None:
            return None

        try:
            manager = CustomUser.objects.select_related("role").get(id=value)
        except CustomUser.DoesNotExist:
            raise serializers.ValidationError(
                "Manager with the provided manager_id was not found"
            )

        if manager.role_id not in [3, 5]:
            raise serializers.ValidationError(
                "Selected manager_id must belong to a Manager or CTO"
            )

        return manager

    def validate_reports_to_id(self, value):
        if value is None:
            return None

        try:
            return CustomUser.objects.select_related("role").get(id=value)
        except CustomUser.DoesNotExist:
            raise serializers.ValidationError(
                "User with the provided reports_to_id was not found"
            )

    def validate(self, data):
        role = data.get("role_id") or getattr(self.instance, "role", None)
        tech_lead = data.get("tech_lead_id", serializers.empty)
        manager = data.get("manager_id", serializers.empty)
        reports_to = data.get("reports_to_id", serializers.empty)

        if tech_lead is serializers.empty:
            tech_lead = getattr(self.instance, "tech_lead", None)

        if manager is serializers.empty:
            manager = getattr(self.instance, "manager", None)

        if reports_to is serializers.empty:
            reports_to = getattr(self.instance, "reports_to", None)

        candidate_id = data.get("candidate", serializers.empty)
        if candidate_id is serializers.empty:
            candidate = getattr(self.instance, "candidate", None)
        else:
            candidate = self._get_candidate(candidate_id)
            self._validate_candidate_onboarding(candidate)

        if role is None:
            raise serializers.ValidationError("role_id is required")

        if role.id == 1 and tech_lead is None:
            raise serializers.ValidationError("tech_lead_id is required for employees")

        if role.id == 1 and tech_lead is not None and tech_lead.manager is None:
            raise serializers.ValidationError(
                "Selected tech_lead_id must already belong to a manager"
            )

        if role.id != 1 and tech_lead is not None:
            raise serializers.ValidationError(
                "Only employees can be assigned a tech lead"
            )

        if role.id == 2 and manager is None:
            raise serializers.ValidationError("manager_id is required for tech leads")

        if role.id == 1 and tech_lead is not None and manager is not None:
            if tech_lead.manager_id != manager.id:
                raise serializers.ValidationError(
                    "tech_lead_id must belong to the selected manager"
                )

        if self.instance is not None and manager is not None and manager.id == self.instance.id:
            raise serializers.ValidationError("A user cannot be their own manager")

        if self.instance is not None and tech_lead is not None and tech_lead.id == self.instance.id:
            raise serializers.ValidationError("A user cannot be their own tech lead")

        if self.instance is not None and reports_to is not None and reports_to.id == self.instance.id:
            raise serializers.ValidationError("A user cannot report to themselves")

        return data

    def create(self, validated_data):
        is_bootstrap = self.context.get("is_bootstrap", False)
        request = self.context.get("request")
        role = validated_data["role_id"]
        tech_lead, manager = self._apply_role_reporting_rules(
            role,
            validated_data.get("tech_lead_id"),
            validated_data.get("manager_id"),
            "A CTO user must exist before creating a manager",
        )
        reports_to = self._resolve_reports_to(
            role,
            tech_lead,
            manager,
            validated_data.get("reports_to_id"),
        )
        candidate = self._get_candidate(validated_data.get("candidate"))

        with transaction.atomic():
            user = CustomUser(
                username=validated_data["username"],
                email=validated_data["email"],
                role=role,
                candidate=candidate,
                tech_lead=tech_lead,
                manager=manager,
                reports_to=reports_to,
            )

            if is_bootstrap:
                temporary_password = "12345678"
                user.set_password(temporary_password)
                user.save()
                user.temporary_password = temporary_password
                user.setup_email_required = False
                user.setup_link = None
            else:
                user.set_unusable_password()
                user.save()
                user.setup_link = send_password_setup_email(user, request=request)
                user.setup_email_required = True

        return user

    def update(self, instance, validated_data):
        role = validated_data.get("role_id", instance.role)
        tech_lead, manager = self._apply_role_reporting_rules(
            role,
            validated_data.get("tech_lead_id", instance.tech_lead),
            validated_data.get("manager_id", instance.manager),
            "A CTO user must exist before assigning a manager",
        )
        reports_to = self._resolve_reports_to(
            role,
            tech_lead,
            manager,
            validated_data.get("reports_to_id", instance.reports_to),
        )

        candidate = instance.candidate
        candidate_id = validated_data.get("candidate", serializers.empty)
        if candidate_id is not serializers.empty:
            candidate = self._get_candidate(candidate_id)

        instance.username = validated_data.get("username", instance.username)
        instance.email = validated_data.get("email", instance.email)
        instance.role = role
        instance.tech_lead = tech_lead
        instance.manager = manager
        instance.reports_to = reports_to
        instance.candidate = candidate
        instance.save()

        return instance


class UserGetSerializer(serializers.ModelSerializer):
    role = serializers.CharField(source="role.designation", read_only=True)
    candidate = serializers.IntegerField(source="candidate.id", read_only=True)
    candidate_name = serializers.CharField(source="candidate.candidate_name", read_only=True)
    tech_lead = serializers.IntegerField(source="tech_lead.id", read_only=True)
    tech_lead_name = serializers.CharField(source="tech_lead.username", read_only=True)
    manager = serializers.IntegerField(source="manager.id", read_only=True)
    manager_name = serializers.CharField(source="manager.username", read_only=True)
    reports_to = serializers.IntegerField(source="reports_to.id", read_only=True)
    reports_to_name = serializers.CharField(source="reports_to.username", read_only=True)
    team_members = serializers.SerializerMethodField()

    class Meta:
        model = CustomUser
        fields = [
            "id",
            "username",
            "first_name",
            "last_name",
            "email",
            "is_active",
            "role",
            "candidate",
            "candidate_name",
            "tech_lead",
            "tech_lead_name",
            "manager",
            "manager_name",
            "reports_to",
            "reports_to_name",
            "team_members",
        ]

    def get_team_members(self, obj):
        return list(obj.team_members.values_list("id", flat=True))


class UserCandidateOptionSerializer(serializers.ModelSerializer):
    job_code = serializers.CharField(source="job_id.id", read_only=True)
    email = serializers.CharField(source="email_id", read_only=True)
    status = serializers.CharField(source="screening_status.screen_status", read_only=True)
    approval_status = serializers.IntegerField(source="job_id.cto_approval", read_only=True)
    recruitment_completed = serializers.SerializerMethodField()

    class Meta:
        model = SourceAndScreen
        fields = [
            "id",
            "candidate_name",
            "email",
            "job_code",
            "status",
            "approval_status",
            "recruitment_completed",
        ]

    def get_recruitment_completed(self, obj):
        recruitment = getattr(obj, "eligible_recruitment_details", None)
        return bool(recruitment and all([
            recruitment.payslip_verification,
            recruitment.offer_letter,
            recruitment.onboarding,
            recruitment.asset_request,
        ]))


class UserMappingGetSerializer(serializers.Serializer):
    user_id = serializers.IntegerField()
    username = serializers.CharField()
    role = serializers.CharField()
    mapping = serializers.CharField()


class SetPasswordSerializer(serializers.Serializer):
    uid = serializers.CharField()
    token = serializers.CharField()
    password = serializers.CharField(write_only=True)

    def validate(self, data):
        try:
            user_id = force_str(urlsafe_base64_decode(data["uid"]))
            user = CustomUser.objects.get(pk=user_id)
        except (CustomUser.DoesNotExist, ValueError, TypeError, OverflowError):
            raise serializers.ValidationError("Invalid password setup link")

        if not token_generator.check_token(user, data["token"]):
            raise serializers.ValidationError("Password setup link is invalid or expired")

        validate_password(data["password"], user=user)
        data["user"] = user
        return data

    def save(self):
        user = self.validated_data["user"]
        user.set_password(self.validated_data["password"])
        user.save(update_fields=["password"])
        return user


class ForgotPasswordRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()

    def validate_email(self, value):
        try:
            user = CustomUser.objects.get(email__iexact=value)
        except CustomUser.DoesNotExist:
            raise serializers.ValidationError("User with this email was not found")

        self.user = user
        return value

    def save(self):
        send_password_reset_code_email(self.user)
        return self.user


class ForgotPasswordResetSerializer(serializers.Serializer):
    email = serializers.EmailField()
    code = serializers.CharField(max_length=6)
    password = serializers.CharField(write_only=True)
    confirm_password = serializers.CharField(write_only=True)

    def validate(self, data):
        if data["password"] != data["confirm_password"]:
            raise serializers.ValidationError("Passwords do not match")

        try:
            user = CustomUser.objects.get(email__iexact=data["email"])
        except CustomUser.DoesNotExist:
            raise serializers.ValidationError("User with this email was not found")

        try:
            reset_code = PasswordResetCode.objects.filter(
                user=user,
                code=data["code"].strip(),
                used_at__isnull=True,
            ).latest("created_at")
        except PasswordResetCode.DoesNotExist:
            raise serializers.ValidationError("Invalid password reset code")

        if reset_code.expires_at <= timezone.now():
            raise serializers.ValidationError("Password reset code has expired")

        validate_password(data["password"], user=user)
        data["user"] = user
        data["reset_code"] = reset_code
        return data

    def save(self):
        user = self.validated_data["user"]
        reset_code = self.validated_data["reset_code"]
        user.set_password(self.validated_data["password"])
        user.save(update_fields=["password"])
        reset_code.used_at = timezone.now()
        reset_code.save(update_fields=["used_at"])
        return user
