from django.urls import path

from attendance.views import (
    AttendanceCalendarView,
    HolidayView,
    LeaveApprovalConfigView,
    LeaveBalanceView,
    LeaveRequestTypeView,
    LeaveRequestView,
)


urlpatterns = [
    path("attendance/calendar/", AttendanceCalendarView.as_view()),
    path("holidays/", HolidayView.as_view()),
    path("leave-approval-configs/", LeaveApprovalConfigView.as_view()),
    path("leave-balances/", LeaveBalanceView.as_view()),
    path("leave-request-types/", LeaveRequestTypeView.as_view()),
    path("leave-requests/", LeaveRequestView.as_view()),
]
