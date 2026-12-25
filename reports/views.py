from django.shortcuts import render

from accounts.decorators import role_required
from accounts.models import User


@role_required(User.Role.DEPARTMENT_HEAD)
def index(request):
    """Course × PO report of one semester (#16)."""
    return render(request, "coming_soon.html", {"title": "Raporlar"})


@role_required(User.Role.DEPARTMENT_HEAD)
def contributions(request):
    """Course → PO contribution matrix, 1–5 (#15)."""
    return render(request, "coming_soon.html", {"title": "Katkı matrisi"})
