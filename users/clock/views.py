from calendar import monthrange
from datetime import date

from rest_framework import status
from rest_framework.views import APIView

from clock.access import filter_clock_queryset
from clock.models import ClockEntry
from clock.serializers import ClockActionSerializer, ClockEntryGetSerializer
from clock.utils import get_office_today
from app.access import AUTHENTICATION_CLASSES, PERMISSION_CLASSES, can_get_endpoint, can_post_to_endpoint, filter_user_queryset
from app.models import CustomUser
from app.views import require_authenticated_user
from config.api_utils import build_error_response, build_success_response


class ClockView(APIView):
    authentication_classes = AUTHENTICATION_CLASSES
    permission_classes = PERMISSION_CLASSES

    def post(self, request):
        auth_error = require_authenticated_user(request)
        if auth_error:
            return auth_error

        if not can_post_to_endpoint(request.user, "clock"):
            return build_error_response(
                "You do not have permission to clock in or clock out",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        serializer = ClockActionSerializer(
            data=request.data,
            context={"user": request.user},
        )
        if serializer.is_valid():
            entry = serializer.save()
            response_serializer = ClockEntryGetSerializer(entry)
            action_label = "Clock in recorded" if request.data.get("action") == "clock_in" else "Clock out recorded"
            return build_success_response(action_label, response_serializer.data)
        return build_error_response(serializer.errors)

    def get(self, request):
        auth_error = require_authenticated_user(request)
        if auth_error:
            return auth_error

        if not can_get_endpoint(request.user, "clock"):
            return build_error_response(
                "You do not have permission to view clock records",
                status_code=status.HTTP_403_FORBIDDEN,
            )

        monthly_summary = request.query_params.get("monthly_summary") == "true"
        if monthly_summary:
            return self._get_monthly_summary(request)

        clock_entries = filter_clock_queryset(
            ClockEntry.objects.select_related("user", "user__role").all(),
            request.user,
        )

        user_id = request.query_params.get("user_id")
        work_date = request.query_params.get("work_date")
        active_only = request.query_params.get("active_only")

        if user_id:
            clock_entries = clock_entries.filter(user_id=user_id)

        if work_date:
            clock_entries = clock_entries.filter(work_date=work_date)

        if active_only == "true":
            clock_entries = clock_entries.filter(
                work_date=get_office_today(),
                clock_out_at__isnull=True,
            )

        serializer = ClockEntryGetSerializer(clock_entries, many=True)
        return build_success_response("Clock records fetched successfully", serializer.data)

    def _get_monthly_summary(self, request):
        office_today = get_office_today()
        month_value = request.query_params.get("month") or office_today.strftime("%Y-%m")

        try:
            year, month = [int(part) for part in month_value.split("-", 1)]
            month_start = date(year, month, 1)
        except (TypeError, ValueError):
            return build_error_response("month must be in YYYY-MM format")

        last_day = monthrange(year, month)[1]
        month_end = date(year, month, last_day)

        if year == office_today.year and month == office_today.month:
            summary_end = office_today
        else:
            summary_end = month_end

        total_days = max((summary_end - month_start).days + 1, 0)
        visible_users = filter_user_queryset(
            CustomUser.objects.select_related("role").all(),
            request.user,
        ).order_by("username")

        entries = ClockEntry.objects.select_related("user", "user__role").filter(
            user_id__in=visible_users.values_list("id", flat=True),
            work_date__gte=month_start,
            work_date__lte=summary_end,
        )

        entries_by_user_id = {}
        for entry in entries:
            entries_by_user_id.setdefault(entry.user_id, []).append(entry)

        rows = []
        for user in visible_users:
            user_entries = entries_by_user_id.get(user.id, [])
            present_days = sum(1 for entry in user_entries if entry.attendance() == "present")
            absent_entries = sum(1 for entry in user_entries if entry.attendance() == "absent")
            absent_days = max(total_days - present_days, absent_entries)

            rows.append(
                {
                    "user_id": user.id,
                    "username": user.username,
                    "role": getattr(getattr(user, "role", None), "designation", None),
                    "month": month_start.strftime("%Y-%m"),
                    "present_days": present_days,
                    "absent_days": absent_days,
                    "total_days": total_days,
                }
            )

        return build_success_response("Monthly attendance summary fetched successfully", rows)
