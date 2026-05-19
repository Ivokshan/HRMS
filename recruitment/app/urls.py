from django.urls import path
from .views import StaffRequestView, SourceAndScreenView, ScreeningView, FeedbackView, RecruitmentDetailsView, TeamTypeView, RoleView, EmployeeTypeRecView, PriorityView, ScreeningStatusView, SourceView, CtoApprovalView, OfferLetterGenerateView
from rest_framework.authtoken.views import obtain_auth_token
from django.conf.urls.static import static
from django.conf import settings

urlpatterns = [
    path('token/', obtain_auth_token),
    path('staffrequest/', StaffRequestView.as_view()),
    path('sourceandscreen/', SourceAndScreenView.as_view()),
    path('screening/', ScreeningView.as_view()),
    path('feedback/', FeedbackView.as_view()),
    path('recruitment/', RecruitmentDetailsView.as_view()),
    path('recruitment/offer-letter/', OfferLetterGenerateView.as_view()),
    path('teamtype/', TeamTypeView.as_view()),
    path('roles/', RoleView.as_view()),
    path('employee-types/', EmployeeTypeRecView.as_view()),
    path('priorities/', PriorityView.as_view()),
    path('screening-statuses/', ScreeningStatusView.as_view()),
    path('source/', SourceView.as_view()),
    path('ctoapproval/', CtoApprovalView.as_view())
] + static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
