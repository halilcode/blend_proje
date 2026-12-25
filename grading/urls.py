from django.urls import path

from .entry_views import grade_entry

app_name = "grading"

urlpatterns = [
    path("", grade_entry, name="grade_entry"),
]
