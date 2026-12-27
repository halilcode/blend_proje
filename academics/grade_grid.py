from collections import defaultdict

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.core.paginator import Paginator
from django.db import transaction
from django.db.models import Q
from django.shortcuts import redirect, render
from django.utils.translation import gettext as _

from .grades import save_grades
from .models import Grade
from .policies import teaching_offering


@login_required
def spreadsheet(request, pk):
    offering = teaching_offering(request.user, pk)
    assessments = list(offering.assessment_set.order_by("pk"))
    roster = offering.enrollment_set.filter(archived=False).select_related("student")
    query = request.GET.get("q", "").strip()
    if query:
        roster = roster.filter(Q(student__first_name__icontains=query) | Q(student__last_name__icontains=query)
                               | Q(student__student_number__icontains=query))
    order = "-student__student_number" if request.GET.get("sort") == "desc" else "student__student_number"
    page = Paginator(roster.order_by(order, "pk"), min(30, max(1, 400 // max(1, len(assessments))))).get_page(request.GET.get("page"))
    existing = {(grade.enrollment_id, grade.assessment_id): grade for grade in Grade.objects.filter(
        enrollment__in=page.object_list, assessment__offering=offering,
    )}
    form = forms.Form(request.POST if request.method == "POST" else None)
    for enrollment in page.object_list:
        for assessment in assessments:
            name = f"{enrollment.pk}_{assessment.pk}"
            grade = existing.get((enrollment.pk, assessment.pk))
            form.fields[f"g{name}"] = forms.DecimalField(
                min_value=0, max_value=assessment.maximum, max_digits=8, decimal_places=2, required=False,
                initial=grade.points if grade else None, label=f"{enrollment.student} — {assessment}",
            )
            form.fields[f"v{name}"] = forms.IntegerField(
                min_value=0, widget=forms.HiddenInput, initial=grade.revision if grade else 0,
            )
    if form.is_valid():
        changes = defaultdict(list)
        for enrollment in page.object_list:
            for assessment in assessments:
                name = f"{enrollment.pk}_{assessment.pk}"
                grade = existing.get((enrollment.pk, assessment.pk))
                points = form.cleaned_data[f"g{name}"]
                revision = form.cleaned_data[f"v{name}"]
                if points != (grade.points if grade else None) or revision != (grade.revision if grade else 0):
                    changes[assessment.pk].append((enrollment, points, revision))
        try:
            with transaction.atomic():
                for assessment in assessments:
                    if changes[assessment.pk]:
                        save_grades(request.user, offering, assessment, changes[assessment.pk])
            messages.success(request, _("Grade changes saved."))
            return redirect(request.get_full_path())
        except ValidationError as exc:
            form.add_error(None, exc)
    rows = []
    for enrollment in page.object_list:
        cells = [(form[f"g{enrollment.pk}_{item.pk}"], form[f"v{enrollment.pk}_{item.pk}"])
                 for item in assessments]
        rows.append((enrollment, cells))
    return render(request, "grade_grid.html", {"offering": offering, "assessments": assessments,
                                               "rows": rows, "form": form, "page": page})
