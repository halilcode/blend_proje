from django.conf import settings
from django.contrib import admin
from django.db import OperationalError, connection
from django.http import JsonResponse
from django.urls import include, path
from django.views.i18n import JavaScriptCatalog

from academics.login import OutcomiaLogin

from academics import administration, api, department, grade_grid, matrix, observatory, outcome_results, participants, records, reporting, transfers, views, workspace

def health(request):
    try:
        with connection.cursor() as cursor:
            cursor.execute("SELECT 1")
    except OperationalError:
        return JsonResponse({"status": "unavailable"}, status=503)
    response = JsonResponse({"status": "ok", "version": settings.APP_VERSION})
    response["Cache-Control"] = "no-store"
    return response


urlpatterns = [
    path("healthz/", health, name="health"),
    path("i18n/javascript/", JavaScriptCatalog.as_view(), name="javascript-catalog"),
    path("i18n/", include("django.conf.urls.i18n")),
    path("api/", api.index, name="api-index"),
    path("api/v1/grades/", api.grades, name="api-grades"),
    path("api/v1/outcomes/", api.outcomes, name="api-outcomes"),
    path("", views.dashboard, name="dashboard"),
    path("workspace/activity/read/", workspace.read_activity, name="workspace-activity-read"),
    path("activity/heartbeat/", participants.heartbeat, name="activity-heartbeat"),
    path("profile/activity/", participants.privacy, name="activity-privacy"),
    path("operations/activity/", participants.administration, name="activity-administration"),
    path("department/engagement/", participants.department_engagement, name="department-engagement"),
    path("offerings/<int:pk>/participants/", participants.directory, name="course-participants"),
    path("offerings/<int:pk>/presence/", participants.course_status, name="course-presence-status"),
    path("offerings/<int:pk>/participants/<int:user_id>/", participants.participant_profile, name="participant-profile"),
    path("offerings/<int:pk>/engagement/", participants.engagement, name="course-engagement"),
    path("profile/", views.account_profile, name="account-profile"),
    path("my-courses/", records.courses, name="my-courses"),
    path("records/<int:enrollment_id>/", records.record, name="course-record"),
    path("my-grades/", records.grades, {"audience": "student"}, name="my-grades"),
    path("department/grades/", records.grades, {"audience": "department"}, name="department-grades"),
    path("department/<int:department_id>/contributions/", department.contribution, name="contribution-matrix"),
    path("operations/users/", administration.users, name="manage-users"),
    path("operations/registry/<str:kind>/", administration.registry, name="manage-registry"),
    path("operations/associations/<str:kind>/", administration.associations, name="manage-associations"),
    path("operations/grades/", records.grades, {"audience": "admin"}, name="admin-grades"),
    path("operations/audit/", administration.history, name="audit-history"),
    path("operations/imports/", administration.imports, name="import-history"),
    path("observatory/", observatory.observatory, name="observatory"),
    path("commands/courses/", observatory.command_courses, name="command-courses"),
    path("admin/", admin.site.urls),
    path("accounts/login/", OutcomiaLogin.as_view(), name="login"),
    path("accounts/", include("django.contrib.auth.urls")),
    path("outcomes/<int:pk>/", views.detail, name="detail"),
    path("simulate/", views.simulate, name="simulate"),
    path("department/results/", outcome_results.outcome_results, name="outcome-results"),
    path("department/<str:kind>/", views.department_settings, name="department-settings"),
    path("analytics/", reporting.analytics, name="analytics"),
    path("reports/personal/", reporting.personal_report, name="personal-report"),
    path("reports/department/", reporting.department_report, name="department-report"),
    path("offerings/<int:pk>/", views.offering, name="offering"),
    path("offerings/<int:pk>/report/", reporting.course_report, name="course-report"),
    path("offerings/<int:pk>/syllabus/", transfers.syllabus, name="syllabus"),
    path("offerings/<int:pk>/matrix/<str:kind>/", matrix.mapping_matrix, name="matrix"),
    path("offerings/<int:pk>/configure/<str:kind>/", views.configure, name="configure"),
    path("offerings/<int:pk>/gradebook/", grade_grid.spreadsheet, name="grade-grid"),
    path("offerings/<int:pk>/grades/<int:assessment_id>/", views.gradebook, name="gradebook"),
    path("offerings/<int:pk>/grades/<int:assessment_id>/publish/", views.publish, name="publish"),
    path("offerings/<int:pk>/grades/<int:assessment_id>/import/", transfers.grade_import, name="grade-import"),
]

