from django.shortcuts import render

from .decorators import role_required
from .models import User


@role_required(User.Role.ADMIN)
def obs_import(request):
    """Import students and enrollments from an OBS CSV export (#18)."""
    return render(request, "coming_soon.html", {"title": "Öğrenci aktarma"})
