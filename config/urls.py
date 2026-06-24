"""Root URL configuration.

API lives under /api/. The two HTML pages (login/signup and the dashboard)
are served by Django directly so the whole app ships as one deployable unit.
"""

from django.contrib import admin
from django.urls import include, path
from django.views.generic import TemplateView

urlpatterns = [
    path("admin/", admin.site.urls),
    # --- API ---
    path("api/", include("accounts.urls")),
    path("api/", include("tasks.urls")),
    # --- Frontend pages ---
    path("", TemplateView.as_view(template_name="index.html"), name="index"),
    path(
        "dashboard/",
        TemplateView.as_view(template_name="dashboard.html"),
        name="dashboard",
    ),
]
