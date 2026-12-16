"""URL routing for the RouteGuard AI API."""

from django.urls import path

from .views import analyze_routes, app_config, get_analysis, health_check

urlpatterns = [
    path("health/", health_check, name="health-check"),
    path("config/", app_config, name="app-config"),
    path("analyze/", analyze_routes, name="analyze-routes"),
    path("analysis/<int:analysis_id>/", get_analysis, name="get-analysis"),
]
