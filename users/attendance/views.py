from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.views import APIView

from attendance.access import (
    can_manage_holidays,
    can_request_leave,
    can_view_leave_requests,
    filter_calendar_user_queryset,
    filter_leave_queryset,
)
from attendance.models import Holiday, LeaveApprovalConfig, LeaveRequest, LeaveRequestType
from attendance.serializers import (
    AttendanceCalendarSerializer,
    HolidayGetSerializer,
    HolidaySerializer,
    LeaveApprovalConfigGetSerializer,
    LeaveApprovalConfigSerializer,
    LeaveApprovalSerializer,
    LeaveRequestGetSerializer,
    LeaveRequestSerializer,
    LeaveRequestTypeSerializer,
    get_leave_balance_payload,
)
from clock.utils import get_office_today
from app.access import AUTHENTICATION_CLASSES, PERMISSION_CLASSES, is_hr
from app.models import CustomUser
from app.views import require_authenticated_user
from config.api_utils import build_error_response, build_success_response


class HolidayView(APIView):
    authentication_classes = AUTHENTICATION_CLASSES
    permission_classes = PERMISSION_CLASSES

    def get(self, request):
        auth_error = require_authenticated_user(request)
        if auth_error:
            return auth_error

        holidays = Holiday.objects.all()
        serializer = HolidayGetSerializer(holidays, many=True)
        return build_success_response("Holidays fetched successfully", serializer.data)

    def post(self, request):
        auth_error = require_authenticated_user(request)
        if auth_error:
            return auth_error

        if not can_manage_holidays(request.user):
            return build_error_response(
                "Only HR can manage holidays",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        serializer = HolidaySerializer(data=request.data, context={"request": request})
        if serializer.is_valid():
            serializer.save()
            return build_success_response(
                "Holiday created successfully",
                HolidayGetSerializer(serializer.instance).data,
                status_code=status.HTTP_201_CREATED,
            )
        return build_error_response(serializer.errors)

    def patch(self, request):
        auth_error = require_authenticated_user(request)
        if auth_error:
            return auth_error

        if not can_manage_holidays(request.user):
            return build_error_response(
                "Only HR can manage holidays",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        holiday_id = request.data.get("id") or request.query_params.get("id")
        if not holiday_id:
            return build_error_response("id is required")

        holiday = get_object_or_404(Holiday.objects.all(), id=holiday_id)
        serializer = HolidaySerializer(holiday, data=request.data, partial=True, context={"request": request})
        if serializer.is_valid():
            serializer.save()
            return build_success_response(
                "Holiday updated successfully",
                HolidayGetSerializer(serializer.instance).data,
            )
        return build_error_response(serializer.errors)

    def delete(self, request):
        auth_error = require_authenticated_user(request)
        if auth_error:
            return auth_error

        if not can_manage_holidays(request.user):
            return build_error_response(
                "Only HR can manage holidays",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        holiday_id = request.data.get("id") or request.query_params.get("id")
        if not holiday_id:
            return build_error_response("id is required")

        holiday = get_object_or_404(Holiday.objects.all(), id=holiday_id)
        holiday.delete()
        return build_success_response("Holiday deleted successfully")


class LeaveApprovalConfigView(APIView):
    authentication_classes = AUTHENTICATION_CLASSES
    permission_classes = PERMISSION_CLASSES

    def get(self, request):
        auth_error = require_authenticated_user(request)
        if auth_error:
            return auth_error

        if not is_hr(request.user):
            return build_error_response(
                "Only HR can view leave approval configurations",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        configs = LeaveApprovalConfig.objects.all()
        request_type = request.query_params.get("request_type")

        if request_type:
            configs = configs.filter(request_type=request_type)

        serializer = LeaveApprovalConfigGetSerializer(configs, many=True)
        return build_success_response(
            "Leave approval configurations fetched successfully",
            serializer.data,
        )

    def post(self, request):
        auth_error = require_authenticated_user(request)
        if auth_error:
            return auth_error

        if not is_hr(request.user):
            return build_error_response(
                "Only HR can configure leave approvals",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        serializer = LeaveApprovalConfigSerializer(data=request.data)
        if serializer.is_valid():
            config = serializer.save()
            response_serializer = LeaveApprovalConfigGetSerializer(
                config,
                context={"request": request},
            )
            return build_success_response(
                "Leave approval configuration saved successfully",
                response_serializer.data,
                status_code=status.HTTP_201_CREATED,
            )
        return build_error_response(serializer.errors)

    def delete(self, request):
        auth_error = require_authenticated_user(request)
        if auth_error:
            return auth_error

        if not is_hr(request.user):
            return build_error_response(
                "Only HR can delete leave approval configurations",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        request_type = request.data.get("request_type") or request.query_params.get("request_type")
        if not request_type:
            return build_error_response("request_type is required")

        configs = LeaveApprovalConfig.objects.filter(
            request_type=request_type,
        )
        if not configs.exists():
            return build_error_response("Leave approval configuration was not found")

        configs.delete()
        return build_success_response("Leave approval configuration deleted successfully")


class LeaveRequestTypeView(APIView):
    authentication_classes = AUTHENTICATION_CLASSES
    permission_classes = PERMISSION_CLASSES

    def get(self, request):
        auth_error = require_authenticated_user(request)
        if auth_error:
            return auth_error

        leave_types = LeaveRequestType.objects.all()
        employee_group = request.query_params.get("employee_group")
        is_active = request.query_params.get("is_active")

        if employee_group:
            leave_types = leave_types.filter(employee_group=employee_group)
        if is_active in ["true", "false"]:
            leave_types = leave_types.filter(is_active=is_active == "true")

        serializer = LeaveRequestTypeSerializer(leave_types, many=True)
        return build_success_response("Leave request types fetched successfully", serializer.data)

    def post(self, request):
        auth_error = require_authenticated_user(request)
        if auth_error:
            return auth_error

        if not is_hr(request.user):
            return build_error_response(
                "Only HR can configure leave request types",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        serializer = LeaveRequestTypeSerializer(data=request.data)
        if serializer.is_valid():
            serializer.save()
            return build_success_response(
                "Leave request type created successfully",
                serializer.data,
                status_code=status.HTTP_201_CREATED,
            )
        return build_error_response(serializer.errors)

    def put(self, request):
        return self._update(request, partial=False)

    def patch(self, request):
        return self._update(request, partial=True)

    def _update(self, request, partial):
        auth_error = require_authenticated_user(request)
        if auth_error:
            return auth_error

        if not is_hr(request.user):
            return build_error_response(
                "Only HR can update leave request types",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        leave_type_id = request.data.get("id") or request.query_params.get("id")
        if not leave_type_id:
            return build_error_response("id is required")

        leave_type = get_object_or_404(LeaveRequestType.objects.all(), id=leave_type_id)
        serializer = LeaveRequestTypeSerializer(leave_type, data=request.data, partial=partial)
        if serializer.is_valid():
            serializer.save()
            return build_success_response(
                "Leave request type updated successfully",
                serializer.data,
            )
        return build_error_response(serializer.errors)

    def delete(self, request):
        auth_error = require_authenticated_user(request)
        if auth_error:
            return auth_error

        if not is_hr(request.user):
            return build_error_response(
                "Only HR can delete leave request types",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        leave_type_id = request.data.get("id") or request.query_params.get("id")
        if not leave_type_id:
            return build_error_response("id is required")

        leave_type = get_object_or_404(LeaveRequestType.objects.all(), id=leave_type_id)
        leave_type.delete()
        return build_success_response("Leave request type deleted successfully")


class LeaveBalanceView(APIView):
    authentication_classes = AUTHENTICATION_CLASSES
    permission_classes = PERMISSION_CLASSES

    def get(self, request):
        auth_error = require_authenticated_user(request)
        if auth_error:
            return auth_error

        payload = get_leave_balance_payload(request.user)
        return build_success_response("Leave balances fetched successfully", payload)


class LeaveRequestView(APIView):
    authentication_classes = AUTHENTICATION_CLASSES
    permission_classes = PERMISSION_CLASSES

    def get(self, request):
        auth_error = require_authenticated_user(request)
        if auth_error:
            return auth_error

        if not can_view_leave_requests(request.user):
            return build_error_response(
                "You do not have permission to view leave requests",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        leave_requests = filter_leave_queryset(
            LeaveRequest.objects.select_related("user", "user__role", "config", "leave_request_type").prefetch_related(
                "approval_steps__approver_role",
                "approval_steps__approver_user",
                "approval_steps__action_by",
            ),
            request.user,
        )
        serializer = LeaveRequestGetSerializer(
            leave_requests,
            many=True,
            context={"user": request.user},
        )
        return build_success_response("Leave requests fetched successfully", serializer.data)

    def post(self, request):
        auth_error = require_authenticated_user(request)
        if auth_error:
            return auth_error

        if not can_request_leave(request.user):
            return build_error_response(
                "You do not have permission to request leave",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        serializer = LeaveRequestSerializer(data=request.data, context={"user": request.user})
        if serializer.is_valid():
            leave_request = serializer.create(serializer.validated_data)
            return build_success_response(
                "Leave request submitted successfully",
                LeaveRequestGetSerializer(
                    leave_request,
                    context={"user": request.user},
                ).data,
                status_code=status.HTTP_201_CREATED,
            )
        return build_error_response(serializer.errors)

    def patch(self, request):
        auth_error = require_authenticated_user(request)
        if auth_error:
            return auth_error

        serializer = LeaveApprovalSerializer(data=request.data, context={"user": request.user})
        if serializer.is_valid():
            leave_request = serializer.save()
            return build_success_response(
                "Leave request updated successfully",
                LeaveRequestGetSerializer(
                    leave_request,
                    context={"user": request.user},
                ).data,
            )
        return build_error_response(serializer.errors)


class AttendanceCalendarView(APIView):
    authentication_classes = AUTHENTICATION_CLASSES
    permission_classes = PERMISSION_CLASSES

    def get(self, request):
        auth_error = require_authenticated_user(request)
        if auth_error:
            return auth_error

        users = filter_calendar_user_queryset(
            CustomUser.objects.select_related("role").all().order_by("username"),
            request.user,
        )

        serializer = AttendanceCalendarSerializer(
            data=request.query_params,
            context={"today": get_office_today()},
        )
        if not serializer.is_valid():
            return build_error_response(serializer.errors)

        payload = serializer.build_calendar(users)
        return build_success_response("Attendance calendar fetched successfully", payload)
