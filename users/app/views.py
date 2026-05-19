from django.contrib.auth import authenticate
from django.shortcuts import get_object_or_404
from django.views.generic import TemplateView
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny
from rest_framework.views import APIView

from .api_utils import build_error_response, build_success_response
from .access import (
    AUTHENTICATION_CLASSES,
    PERMISSION_CLASSES,
    can_get_endpoint,
    can_post_to_endpoint,
    can_write_endpoint,
    filter_user_queryset,
    format_user_with_role,
    get_allowed_actions,
    get_descendant_user_ids,
    get_reporting_chain,
    get_role_name,
    is_hr,
)
from .models import CustomUser, RecruitmentDetails, SourceAndScreen
from .serializers import (
    ForgotPasswordRequestSerializer,
    ForgotPasswordResetSerializer,
    SetPasswordSerializer,
    UserCandidateOptionSerializer,
    UserCreateSerializer,
    UserGetSerializer,
    UserMappingGetSerializer,
)


def require_authenticated_user(request):
    if not request.user or not request.user.is_authenticated:
        return build_error_response(
            "Authentication credentials were not provided",
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
    return None


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        username = str(request.data.get("username", "")).strip()
        password = str(request.data.get("password", ""))

        if not username or not password:
            return build_error_response("username and password are required for login")

        user = authenticate(username=username, password=password)
        if user is None:
            return build_error_response(
                "Invalid username or password",
                status_code=status.HTTP_401_UNAUTHORIZED,
            )

        token, _ = Token.objects.get_or_create(user=user)
        return build_success_response(
            "Login successful",
            {
                "token": token.key,
                "user_id": user.id,
                "username": user.username,
                "role": get_role_name(user),
                "allowed_actions": get_allowed_actions(user),
            },
        )


class DashboardView(APIView):
    authentication_classes = AUTHENTICATION_CLASSES
    permission_classes = PERMISSION_CLASSES

    def get(self, request):
        auth_error = require_authenticated_user(request)
        if auth_error:
            return auth_error

        visible_users = filter_user_queryset(CustomUser.objects.all(), request.user)
        serializer = UserGetSerializer(request.user)
        return build_success_response(
            "Dashboard fetched successfully",
            {
                "user": serializer.data,
                "role": get_role_name(request.user),
                "summary": {
                    "visible_users": visible_users.count(),
                    "active_members": visible_users.filter(is_active=True).count(),
                    "inactive_members": visible_users.filter(is_active=False).count(),
                },
            },
        )


class UserCreateView(APIView):
    authentication_classes = AUTHENTICATION_CLASSES
    permission_classes = [AllowAny]

    def post(self, request):
        is_bootstrap = CustomUser.objects.count() == 0
        if not is_bootstrap:
            auth_error = require_authenticated_user(request)
            if auth_error:
                return auth_error

        if not is_bootstrap and not can_post_to_endpoint(request.user, "usercreate"):
            return build_error_response(
                "You do not have permission to create users",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        serializer = UserCreateSerializer(
            data=request.data,
            context={"is_bootstrap": is_bootstrap, "request": request},
        )
        if not serializer.is_valid():
            return build_error_response(serializer.errors)

        user = serializer.save()
        payload = {
            "id": user.id,
            "username": user.username,
            "email": user.email,
        }

        if is_bootstrap:
            payload["temporary_password"] = getattr(user, "temporary_password", None)
        else:
            payload["setup_email_required"] = True
            payload["invitation_sent"] = True
            payload["setup_link"] = getattr(user, "setup_link", None)

        return build_success_response(
            "User created successfully",
            payload,
            status_code=status.HTTP_201_CREATED,
        )

    def get(self, request):
        auth_error = require_authenticated_user(request)
        if auth_error:
            return auth_error

        if not can_get_endpoint(request.user, "usercreate"):
            return build_error_response(
                "You do not have permission to view user data",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        if request.query_params.get("eligible_candidates") == "true":
            if not is_hr(request.user):
                return build_error_response(
                    "Only HR can view eligible candidates for user creation",
                    status_code=status.HTTP_403_FORBIDDEN,
                )

            eligible_candidates = SourceAndScreen.objects.select_related(
                "job_id",
                "screening_status",
            ).prefetch_related("candidates").filter(
                screening_status_id=2,
                job_id__cto_approval=1,
                candidates__payslip_verification=True,
                candidates__offer_letter=True,
                candidates__onboarding=True,
                candidates__asset_request=True,
                customuser__isnull=True,
            ).distinct()

            for candidate in eligible_candidates:
                recruitment = candidate.candidates.filter(
                    payslip_verification=True,
                    offer_letter=True,
                    onboarding=True,
                    asset_request=True,
                ).first()
                candidate.eligible_recruitment_details = recruitment

            serializer = UserCandidateOptionSerializer(eligible_candidates, many=True)
            return build_success_response(
                "Eligible candidates fetched successfully",
                serializer.data,
            )

        users = CustomUser.objects.select_related(
            "role",
            "candidate",
            "manager",
            "tech_lead",
            "reports_to",
        ).prefetch_related("team_members").all()
        users = filter_user_queryset(users, request.user)

        user_id = request.query_params.get("id")
        candidate_id = request.query_params.get("candidate_id")
        role_id = request.query_params.get("role_id")
        managers_only = request.query_params.get("managers_only")

        if managers_only == "true":
            users = users.filter(role_id__in=[3, 5])

        if user_id:
            user = get_object_or_404(users, id=user_id)
            serializer = UserGetSerializer(user)
            return build_success_response("User fetched successfully", serializer.data)

        if candidate_id:
            users = users.filter(candidate_id=candidate_id)

        if role_id:
            users = users.filter(role_id=role_id)

        serializer = UserGetSerializer(users, many=True)
        return build_success_response("Users fetched successfully", serializer.data)

    def put(self, request):
        return self._update(request, partial=False)

    def patch(self, request):
        return self._update(request, partial=True)

    def _update(self, request, partial):
        auth_error = require_authenticated_user(request)
        if auth_error:
            return auth_error

        if not can_write_endpoint(request.user, "usercreate"):
            return build_error_response(
                "You do not have permission to update users",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        user_id = request.data.get("id") or request.query_params.get("id")
        if not user_id:
            return build_error_response("id is required")

        users = filter_user_queryset(
            CustomUser.objects.select_related("role", "candidate", "manager").all(),
            request.user,
        )
        user = get_object_or_404(users, id=user_id)

        serializer = UserCreateSerializer(user, data=request.data, partial=partial)
        if not serializer.is_valid():
            return build_error_response(serializer.errors)

        updated_user = serializer.save()
        response_serializer = UserGetSerializer(updated_user)
        return build_success_response(
            "User updated successfully",
            response_serializer.data,
        )

    def delete(self, request):
        auth_error = require_authenticated_user(request)
        if auth_error:
            return auth_error

        if not can_write_endpoint(request.user, "usercreate"):
            return build_error_response(
                "You do not have permission to delete users",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        user_id = request.data.get("id") or request.query_params.get("id")
        if not user_id:
            return build_error_response("id is required")

        users = filter_user_queryset(CustomUser.objects.all(), request.user)
        user = get_object_or_404(users, id=user_id)

        if user.id == request.user.id:
            return build_error_response(
                "You cannot delete your own user account",
                status_code=status.HTTP_400_BAD_REQUEST,
            )

        user.delete()
        return build_success_response("User deleted successfully")


class UserMappingView(APIView):
    authentication_classes = AUTHENTICATION_CLASSES
    permission_classes = PERMISSION_CLASSES

    def _format_group(self, users):
        users = [user for user in users if user is not None]
        if not users:
            return None
        return ", ".join(format_user_with_role(user) for user in users)

    def _build_mapping_for_user(self, user):
        hr_group = self._format_group(self.hr_users_cache)

        if user.role_id == 1:
            parts = [format_user_with_role(user)]
            tech_lead = next(
                (item for item in self.user_reporting_chain_cache[user.id] if item.role_id == 2),
                None,
            )
            manager = next(
                (item for item in self.user_reporting_chain_cache[user.id] if item.role_id == 3),
                None,
            )
            if tech_lead is not None:
                parts.append(format_user_with_role(tech_lead))
            if manager is not None:
                parts.append(format_user_with_role(manager))
            if hr_group:
                parts.append(hr_group)
            return " -> ".join(parts)

        if user.role_id == 2:
            employee_group = self._format_group(
                [
                    team_member
                    for team_member in self.descendant_user_cache[user.id]
                    if team_member.role_id == 1
                ]
            )
            manager = next(
                (item for item in self.user_reporting_chain_cache[user.id] if item.role_id == 3),
                None,
            )
            parts = []
            if employee_group:
                parts.append(employee_group)
            parts.append(format_user_with_role(user))
            if manager is not None:
                parts.append(format_user_with_role(manager))
            if hr_group:
                parts.append(hr_group)
            return " -> ".join(parts)

        if user.role_id == 3:
            subordinate_group = self._format_group(
                [
                    team_member
                    for team_member in self.descendant_user_cache[user.id]
                    if team_member.role_id in [1, 2]
                ]
            )
            cto_group = self._format_group(self.cto_users_cache)
            parts = []
            if subordinate_group:
                parts.append(subordinate_group)
            parts.append(format_user_with_role(user))
            if cto_group:
                parts.append(cto_group)
            if hr_group:
                parts.append(hr_group)
            return " -> ".join(parts)

        if user.role_id == 5:
            subordinate_group = self._format_group(
                [
                    team_member
                    for team_member in self.descendant_user_cache[user.id]
                    if team_member.role_id in [1, 2, 3]
                ]
            )
            parts = []
            if subordinate_group:
                parts.append(subordinate_group)
            parts.append(format_user_with_role(user))
            if hr_group:
                parts.append(hr_group)
            return " -> ".join(parts)

        return " -> ".join(
            [
                part
                for part in [
                    format_user_with_role(user),
                    hr_group if user.role_id != 4 else None,
                ]
                if part
            ]
        )

    def get(self, request):
        auth_error = require_authenticated_user(request)
        if auth_error:
            return auth_error

        base_queryset = CustomUser.objects.select_related(
            "role",
            "manager",
            "tech_lead",
            "reports_to",
        ).all().order_by("username")

        self.hr_users_cache = list(base_queryset.filter(role_id=4))
        self.cto_users_cache = list(base_queryset.filter(role_id=5))

        all_users = list(base_queryset)
        all_users_by_id = {user.id: user for user in all_users}

        self.user_reporting_chain_cache = {}
        self.descendant_user_cache = {}
        for user in all_users:
            self.user_reporting_chain_cache[user.id] = get_reporting_chain(user)
            descendant_ids = get_descendant_user_ids(user)
            self.descendant_user_cache[user.id] = [
                all_users_by_id[user_id]
                for user_id in descendant_ids
                if user_id in all_users_by_id
            ]

        if is_hr(request.user):
            target_users = all_users
        else:
            target_users = [all_users_by_id[request.user.id]]

        payload = []
        for user in target_users:
            payload.append(
                {
                    "user_id": user.id,
                    "username": user.username,
                    "role": getattr(user.role, "designation", None),
                    "mapping": self._build_mapping_for_user(user),
                }
            )

        serializer = UserMappingGetSerializer(payload, many=True)
        return build_success_response(
            "User mappings fetched successfully",
            serializer.data,
        )


class SetPasswordView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = SetPasswordSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return build_success_response("Password set successfully")
        return build_error_response(serializer.errors)


class ForgotPasswordRequestView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = ForgotPasswordRequestSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return build_success_response("Password reset code sent successfully")
        return build_error_response(serializer.errors)


class ForgotPasswordResetView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = ForgotPasswordResetSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return build_success_response("Password reset successfully")
        return build_error_response(serializer.errors)


class SetPasswordPageView(TemplateView):
    template_name = "set_password.html"


class ForgotPasswordPageView(TemplateView):
    template_name = "forgot_password.html"
