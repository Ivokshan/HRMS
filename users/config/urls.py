from django.contrib import admin
from django.urls import include, path
from django.views.generic import TemplateView


urlpatterns = [
    path("", TemplateView.as_view(template_name="index.html")),
    path("tables/", TemplateView.as_view(template_name="api_tables.html")),
    path("admin/", admin.site.urls),
    path("api/", include("attendance.urls")),
    path("api/", include("clock.urls")),
    path("api/", include("app.urls")),
]
