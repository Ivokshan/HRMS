from django.urls import path

from clock.views import ClockView


urlpatterns = [
    path("clock/", ClockView.as_view()),
]

