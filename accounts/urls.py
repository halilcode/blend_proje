from django.urls import path

from .obs_import import obs_import

app_name = "accounts"

urlpatterns = [
    path("ogrenci/", obs_import, name="obs_import"),
]
