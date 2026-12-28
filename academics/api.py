from django.http import JsonResponse
from django.views.decorators.http import require_safe

from .models import ProgramOutcome
from .policies import grade_scope


@require_safe
def index(request):
    return JsonResponse({"version": "v1", "authentication": "Django session cookie",
                         "endpoints": {"grades": "/api/v1/grades/", "outcomes": "/api/v1/outcomes/"}})


@require_safe
def grades(request):
    if not request.user.is_authenticated or not request.user.is_active:
        return JsonResponse({"error": "Authentication required"}, status=401)
    results = grade_scope(request.user).filter(assessment__published=True).order_by("pk")[:250]
    data = results.values("enrollment__offering__course__code", "enrollment__offering__term__name",
                          "enrollment__student__student_number", "assessment__name", "points", "assessment__maximum")
    response = JsonResponse({"results": list(data), "max_results": 250})
    response["Cache-Control"] = "private, no-store"
    return response


@require_safe
def outcomes(request):
    if not request.user.is_authenticated or not request.user.is_active:
        return JsonResponse({"error": "Authentication required"}, status=401)
    results = ProgramOutcome.objects.filter(department_id=request.user.department_id, archived=False)
    return JsonResponse({"results": list(results.values("number", "title", "description", "threshold"))})
