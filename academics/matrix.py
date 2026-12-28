from decimal import Decimal

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils.translation import gettext as _, gettext_lazy

from . import models as m
from .policies import teaching_offering


@login_required
def mapping_matrix(request, pk, kind):
    offering = teaching_offering(request.user, pk)
    if kind == "assessment":
        left = list(offering.assessment_set.order_by("name"))
        right = list(offering.learningoutcome_set.order_by("code"))
        model, source, target, scoped = m.AssessmentWeight, "assessment", "learning", {"assessment__offering": offering}
        title = gettext_lazy("Assessment to learning outcome")
    elif kind == "outcome":
        left = list(offering.learningoutcome_set.order_by("code"))
        right = list(m.ProgramOutcome.objects.filter(department=offering.course.department))
        model, source, target, scoped = m.OutcomeWeight, "learning", "outcome", {"learning__offering": offering}
        title = gettext_lazy("Learning to program outcome")
    else:
        raise Http404
    keys = (source + "_id", target + "_id")
    current = {(a, b): value for a, b, value in model.objects.filter(**scoped).values_list(*keys, "weight")}
    form = forms.Form(request.POST or None)
    cells = {}
    for row in left:
        for column in right:
            cell_id = f"w{row.pk}_{column.pk}"
            cells[cell_id] = row.pk, column.pk
            value = current.get((row.pk, column.pk))
            form.fields[cell_id] = forms.DecimalField(
                min_value=0, max_value=100, decimal_places=2, required=False,
                initial=(value * 100).quantize(Decimal(".01")) if value is not None else None,
                widget=forms.NumberInput(attrs={"aria-label": f"{row} → {column}", "data-weight": ""}),
            )
    if form.is_valid():
        with transaction.atomic():
            m.Offering.objects.select_for_update().get(pk=offering.pk)
            teaching_offering(request.user, offering.pk)
            for cell_id, (row_id, column_id) in cells.items():
                value = form.cleaned_data[cell_id]
                lookup = {keys[0]: row_id, keys[1]: column_id}
                if value is None:
                    model.objects.filter(**lookup).delete()
                else:
                    model.objects.update_or_create(**lookup, defaults={"weight": value / Decimal(100)})
            m.AuditLog.objects.create(offering=offering, actor=request.user, action="Outcome mappings saved")
        messages.success(request, _("Outcome mappings saved."))
        return redirect("matrix", pk=pk, kind=kind)
    matrix = [(row, [form[f"w{row.pk}_{column.pk}"] for column in right]) for row in left]
    return render(request, "matrix.html", {"offering": offering, "title": title,
                                          "columns": right, "form": form, "matrix": matrix})

