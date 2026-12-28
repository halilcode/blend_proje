from io import BytesIO

from django import forms
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core import signing
from django.core.exceptions import ValidationError
from django.db import transaction
from django.http import Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _

from . import models as m
from .policies import contribution_offerings, is_admin
from .scoring import profile


def matrix_weights(offerings, outcomes):
    return {(row.offering_id, row.outcome_id): row.weight for row in m.CourseWeight.objects.filter(
        offering__in=offerings, outcome__in=outcomes,
    )}


@login_required
def contribution(request, department_id):
    actor = request.user
    if not is_admin(actor) and (actor.role != "head" or actor.department_id != department_id):
        raise Http404
    department = get_object_or_404(m.Department, pk=department_id)
    base = contribution_offerings(actor).filter(course__department=department)
    terms = m.Term.objects.filter(offering__in=base).distinct().order_by("-starts_on")
    outcomes = list(m.ProgramOutcome.objects.filter(department=department, archived=False))
    term = request.GET.get("term", "")
    query = request.GET.get("q", "").strip()
    offerings = base.filter(course__archived=False)
    if term.isdigit():
        offerings = offerings.filter(term_id=term)
    if query:
        from django.db.models import Q
        offerings = offerings.filter(Q(course__code__icontains=query) | Q(course__title__icontains=query))
    offerings = list(offerings.order_by("-term__starts_on", "course__code", "section").prefetch_related("learningoutcome_set"))
    current = matrix_weights(offerings, outcomes)
    if request.GET.get("export") == "xlsx":
        from openpyxl import Workbook
        book = Workbook()
        sheet = book.active
        sheet.append([_("Course offering"), *[f"PO {item.number}: {item.title}" for item in outcomes]])
        for offering in offerings:
            sheet.append([str(offering), *[current.get((offering.pk, item.pk)) for item in outcomes]])
        for cells in sheet.iter_rows():
            for cell in cells:
                if isinstance(cell.value, str):
                    cell.data_type = "s"
        output = BytesIO()
        book.save(output)
        response = HttpResponse(output.getvalue(), content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
        response["Content-Disposition"] = 'attachment; filename="contribution-matrix.xlsx"'
        return response

    keys = {(row.pk, outcome.pk): f"w_{row.pk}_{outcome.pk}" for row in offerings for outcome in outcomes}
    form = forms.Form(request.POST or None)
    form.fields["version"] = forms.CharField(widget=forms.HiddenInput)
    students = m.User.objects.filter(department=department, role="student", enrollment__offering__in=base).distinct()
    form.fields["student"] = forms.ModelChoiceField(queryset=students, required=False, label=_("Preview for student"))
    offering_names = {row.pk: str(row) for row in offerings}
    outcome_numbers = {row.pk: row.number for row in outcomes}
    for key, name in keys.items():
        form.fields[name] = forms.IntegerField(
            min_value=1, max_value=5, required=False, initial=current.get(key),
            widget=forms.NumberInput(attrs={"aria-label": f"{offering_names[key[0]]} → PO {outcome_numbers[key[1]]}", "data-level": ""}),
        )

    def snapshot(weights):
        return [[name, weights.get(key)] for key, name in keys.items()]

    form.fields["version"].initial = signing.dumps(snapshot(current), salt="contribution-matrix")
    preview = None
    if form.is_valid():
        try:
            expected = signing.loads(form.cleaned_data["version"], salt="contribution-matrix")
            with transaction.atomic():
                list(m.Offering.objects.select_for_update().filter(pk__in=[row.pk for row in offerings]).order_by("pk"))
                live = matrix_weights(offerings, outcomes)
                if expected != snapshot(live):
                    raise ValidationError(_("The matrix changed. Reload before editing."))
                proposed = {key: form.cleaned_data[name] for key, name in keys.items()}
                changes = []
                student = form.cleaned_data["student"]
                is_preview = request.POST.get("action") == "preview"
                if is_preview and student is None:
                    raise ValidationError(_("Select a student to preview the affected outcome scores."))
                ids = [row.pk for row in offerings]
                old_scores = profile(student, offering_ids=ids) if is_preview else {}
                for (offering_id, outcome_id), value in proposed.items():
                    old = live.get((offering_id, outcome_id))
                    if old == value:
                        continue
                    entry = m.CourseWeight.objects.filter(offering_id=offering_id, outcome_id=outcome_id)
                    if value is None:
                        entry.delete()
                    else:
                        m.CourseWeight.objects.update_or_create(
                            offering_id=offering_id, outcome_id=outcome_id, defaults={"weight": value},
                        )
                    changes.append({"offering": offering_id, "outcome": outcome_id, "before": old, "after": value})
                if is_preview:
                    new_scores = profile(student, offering_ids=ids)
                    preview = [(outcome, getattr(old_scores.get(outcome.pk), "value", None),
                                getattr(new_scores.get(outcome.pk), "value", None)) for outcome in outcomes]
                    transaction.set_rollback(True)
                elif changes:
                    m.AuditLog.objects.create(actor=actor, action="Contribution matrix updated",
                                              detail={"department": department.pk, "term": term, "changes": changes})
            if not is_preview:
                messages.success(request, _("%(count)s contributions saved.") % {"count": len(changes)})
                return redirect(request.get_full_path())
        except (signing.BadSignature, ValidationError) as exc:
            form.add_error(None, str(exc))

    rows = [(offering, [form[keys[(offering.pk, outcome.pk)]] for outcome in outcomes]) for offering in offerings]
    statistics = []
    for outcome in outcomes:
        weights = [weight for (_, outcome_id), weight in current.items() if outcome_id == outcome.pk]
        statistics.append((outcome, len(weights), sum(weights), sum(weights) / len(weights) if weights else None))
    history = m.AuditLog.objects.filter(action="Contribution matrix updated", detail__department=department.pk).select_related("actor")
    export_params = request.GET.copy()
    export_params["export"] = "xlsx"
    return render(request, "contribution.html", {
        "department": department, "form": form, "rows": rows, "outcomes": outcomes, "terms": terms,
        "statistics": statistics, "history": history.order_by("-created_at")[:20], "preview": preview,
        "export_query": export_params.urlencode(),
        "missing": sum(not any((row.pk, po.pk) in current for po in outcomes) for row in offerings),
    })
