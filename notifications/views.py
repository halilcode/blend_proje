from django.shortcuts import render

from accounts.decorators import role_required
from accounts.models import User


@role_required(User.Role.STUDENT)
def index(request):
    """Notifications of the signed-in student (#38)."""
    return render(request, "coming_soon.html", {"title": "Bildirimler"})
