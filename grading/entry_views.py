from django.shortcuts import render

from accounts.decorators import role_required
from accounts.models import User


@role_required(User.Role.INSTRUCTOR)
def grade_entry(request):
    """Student × assessment grade table and file upload (#13, #9, #14)."""
    return render(request, "coming_soon.html", {"title": "Not girişi"})
