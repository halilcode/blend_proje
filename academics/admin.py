from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect
from django.urls import reverse

from . import models
from .policies import is_admin


def authorized_maintenance(request):
    return is_admin(request.user) and request.user.is_staff and request.user.is_superuser


def maintenance_login(request):
    if not request.user.is_authenticated:
        return redirect_to_login(request.get_full_path(), reverse("login"))
    if not authorized_maintenance(request):
        raise PermissionDenied
    return redirect("admin:index")


admin.site.has_permission = authorized_maintenance
admin.site.login = maintenance_login


class ReadOnlyMaintenance(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(models.User)
class AccountAdmin(ReadOnlyMaintenance, UserAdmin):
    fieldsets = UserAdmin.fieldsets + (
        ("Academic profile", {"fields": ["role", "department", "student_number", "cohort"]}),
    )


for model in (
    models.Department, models.Course, models.Term, models.Offering, models.Enrollment,
    models.ProgramOutcome, models.LearningOutcome, models.Assessment, models.Grade,
    models.AssessmentWeight, models.OutcomeWeight, models.CourseWeight,
):
    admin.site.register(model, ReadOnlyMaintenance)

for model in tuple(admin.site._registry):
    if model._meta.label_lower == "auth.group":
        admin.site.unregister(model)
