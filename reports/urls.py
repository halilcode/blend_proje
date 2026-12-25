from django.urls import path

from . import views

app_name = "reports"

urlpatterns = [
    path("", views.index, name="index"),
    path("katki-matrisi/", views.contributions, name="contributions"),
]
