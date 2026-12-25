from django.shortcuts import render

from accounts.decorators import role_required
from accounts.models import User


@role_required(User.Role.INSTRUCTOR)
def course_list(request):
    """Courses the instructor teaches (#12)."""
    return render(request, "coming_soon.html", {"title": "Derslerim"})
