from django.urls import path

from . import views

app_name = "academics"

urlpatterns = [
    path("", views.course_list, name="course_list"),
    path("<int:offering_id>/", views.offering_detail, name="offering_detail"),
    path("<int:offering_id>/agirliklar/", views.weights, name="weights"),
    path("<int:offering_id>/lo/ekle/", views.lo_add, name="lo_add"),
    path("<int:offering_id>/lo/<int:pk>/", views.lo_edit, name="lo_edit"),
    path("<int:offering_id>/lo/<int:pk>/sil/", views.lo_delete, name="lo_delete"),
    path("<int:offering_id>/degerlendirme/ekle/", views.assessment_add, name="assessment_add"),
    path("<int:offering_id>/degerlendirme/<int:pk>/", views.assessment_edit, name="assessment_edit"),
    path("<int:offering_id>/degerlendirme/<int:pk>/sil/", views.assessment_delete, name="assessment_delete"),
]
