from django.urls import path

from .views import (
    DashboardView,
    ForgotPasswordPageView,
    ForgotPasswordRequestView,
    ForgotPasswordResetView,
    LoginView,
    SetPasswordPageView,
    SetPasswordView,
    UserCreateView,
    UserMappingView,
)


urlpatterns = [
    path("login/", LoginView.as_view()),
    path("dashboard/", DashboardView.as_view()),
    path("set-password/", SetPasswordView.as_view()),
    path("forgot-password/request-code/", ForgotPasswordRequestView.as_view()),
    path("forgot-password/reset/", ForgotPasswordResetView.as_view()),
    path("usercreate/", UserCreateView.as_view()),
    path("user-mapping/", UserMappingView.as_view()),
    path(
        "set-password-page/",
        SetPasswordPageView.as_view(),
        name="set-password-page",
    ),
    path(
        "forgot-password-page/",
        ForgotPasswordPageView.as_view(),
        name="forgot-password-page",
    ),
]
