from django import forms
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Avg, Count
from django.http import Http404
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.translation import gettext as _, gettext_lazy, override
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from . import models as m
from .grades import save_grades
from .notifications import notify_grade_publication, notify_threshold_crossings, threshold_snapshot
from .insights import offering_insights, peer_comparisons
from .policies import contribution_offerings, is_admin, is_student, managed_offering, managed_offerings, teaching_offering
from .presentation import enrolled_course_summaries, outcome_flow
from .scoring import profile, weighted


def rows(user, scores):
    return [(po, scores.get(po.pk, weighted(()))) for po in
            m.ProgramOutcome.objects.filter(department_id=user.department_id)]


@login_required
@never_cache
def dashboard(request):
    user = request.user
    if is_admin(user):
        from .administration import dashboard as admin_dashboard
        return admin_dashboard(request)
    if user.role == "head":
        from .reporting import analytics
        return analytics(request)
    if not is_student(user):
        offerings = managed_offerings(user).order_by("-term__starts_on", "course__code")
        assessments = m.Assessment.objects.filter(offering__in=offerings)
        enrollments = m.Enrollment.objects.filter(offering__in=offerings)
        expected = sum(item["entries"] for item in assessments.values("pk").annotate(entries=Count("offering__enrollment")))
        grades = m.Grade.objects.filter(assessment__offering__in=offerings)
        activity = m.AuditLog.objects.filter(offering__in=offerings).select_related("offering", "actor").order_by("-created_at")[:8]
        overview = [
            (_("Enrolled students"), enrollments.values("student").distinct().count()),
            (_("Missing grade entries"), max(0, expected - grades.count())),
            (_("Unpublished assessments"), assessments.filter(published=False).count()),
            (_("Assessments without LO mappings"), assessments.filter(lo_weights__isnull=True).count()),
        ]
        recent_results = assessments.filter(published=True).select_related("offering__course").annotate(
            mean=Avg("grade__points"),
        ).order_by("-pk")[:10]
        return render(request, "staff.html", {"offerings": offerings, "overview": overview,
                                               "activity": activity, "recent_results": recent_results})
    enrollments = m.Enrollment.objects.filter(student=user).select_related("offering__course", "offering__term")
    terms = m.Term.objects.filter(offering__enrollment__student=user).distinct().order_by("-starts_on")
    term = request.GET.get("term", "")
    term = int(term) if term.isdigit() else None
    outcomes = rows(user, profile(user, term_id=term))
    if term:
        enrollments = enrollments.filter(offering__term_id=term)
    recent = m.Grade.objects.filter(enrollment__in=enrollments, assessment__published=True).select_related(
        "assessment", "enrollment__offering__course").order_by("-updated_at")[:5]
    observed = [pair for pair in outcomes if pair[1].value is not None]
    chart = [{"number": po.number, "id": po.pk, "value": float(score.value) if score.value is not None else None}
             for po, score in outcomes]
    progress = []
    for period in terms:
        values = [score.value for score in profile(user, term_id=period.pk).values() if score.value is not None]
        progress.append((period, sum(values) / len(values) if values else None, len(values)))
    return render(request, "student.html", {
        "progress": progress, "comparisons": peer_comparisons(user, recent),
        "active_term": next((period for period in terms if period.pk == term), None), "current_term": terms[0] if terms else None,
        "overall": sum(score.value for _, score in observed) / len(observed) if observed else None,
        "courses": enrolled_course_summaries(user, enrollments),
        "outcomes": outcomes, "enrollments": enrollments, "terms": terms, "term": term, "recent": recent,
        "measured": len(observed), "provisional_count": sum(score.provisional for _, score in observed), "chart": chart,
        "strongest": max(observed, key=lambda pair: pair[1].value, default=None),
        "weakest": min(observed, key=lambda pair: pair[1].value, default=None),
    })


@login_required
def detail(request, pk):
    if not is_student(request.user):
        raise Http404
    po = get_object_or_404(m.ProgramOutcome, pk=pk, department_id=request.user.department_id)
    term = request.GET.get("term", "")
    score = profile(request.user, term_id=int(term) if term.isdigit() else None).get(pk, weighted(()))
    return render(request, "detail.html", {"po": po, "score": score, "flow": outcome_flow(po, score), "term": term if term.isdigit() else ""})


@login_required
def simulate(request):
    if not is_student(request.user):
        raise Http404
    assessments = m.Assessment.objects.filter(offering__enrollment__student=request.user).select_related(
        "offering__course", "offering__term").order_by("offering__course__code", "name")
    form = forms.Form(request.POST or None)
    for assessment in assessments:
        form.fields[str(assessment.pk)] = forms.DecimalField(
            label=f"{assessment.offering} / {assessment.name} (max {assessment.maximum})",
            min_value=0, max_value=assessment.maximum, decimal_places=2, required=False)
    results = []
    baseline = profile(request.user)
    if form.is_valid():
        overrides = {int(pk): value for pk, value in form.cleaned_data.items() if value is not None}
        for po, score in rows(request.user, profile(request.user, overrides=overrides)):
            old = baseline.get(po.pk, weighted(())).value
            delta = score.value - old if score.value is not None and old is not None else None
            results.append((po, old, score.value, delta))
    projections = {po.pk: score for po, _, score, _ in results}
    chart = [{"number": po.number, "id": po.pk, "value": score.value, "projected": projections.get(po.pk)}
             for po, score in rows(request.user, baseline)]
    return render(request, "simulate.html", {"form": form, "results": results, "chart": chart})


@login_required
def offering(request, pk):
    item = managed_offering(request.user, pk)
    roster = item.enrollment_set.select_related("student").order_by("student__student_number")
    if request.user.role == "head" and not is_admin(request.user):
        roster = roster.filter(student__department_id=request.user.department_id)
    enrollments = list(roster)
    outcomes = m.ProgramOutcome.objects.filter(department=item.course.department)
    return render(request, "offering.html", {
        **offering_insights(item, enrollments, outcomes),
        "can_teach": request.user.role == "instructor" or is_admin(request.user),
        "offering": item, "assessments": item.assessment_set.order_by("pk"),
        "learning": item.learningoutcome_set.order_by("code"),
        "enrollments": enrollments,
        "events": item.auditlog_set.select_related("actor").order_by("-created_at")[:12],
    })


@login_required
@require_POST
def publish(request, pk, assessment_id):
    item = teaching_offering(request.user, pk)
    with transaction.atomic():
        m.Offering.objects.select_for_update().get(pk=item.pk)
        teaching_offering(request.user, item.pk)
        assessment = get_object_or_404(m.Assessment.objects.select_for_update(), offering=item, pk=assessment_id)
        previous = assessment.published
        publishing = request.POST.get("published") == "1"
        check_threshold = settings.THRESHOLD_EMAIL_ENABLED and publishing and not previous
        before = threshold_snapshot(assessment) if check_threshold else {}
        assessment.published = publishing
        assessment.save(update_fields=["published"])
        m.AuditLog.objects.create(offering=item, actor=request.user, action="Publication changed",
                                  detail={"assessment": assessment.pk, "published": assessment.published, "previous": previous})
        if check_threshold:
            after = threshold_snapshot(assessment)
            transaction.on_commit(lambda: notify_threshold_crossings(before, after), robust=True)
        if assessment.published and not previous:
            transaction.on_commit(lambda: notify_grade_publication(assessment), robust=True)
    return redirect("offering", pk=pk)


@login_required
def gradebook(request, pk, assessment_id):
    item = teaching_offering(request.user, pk)
    assessment = get_object_or_404(m.Assessment, offering=item, pk=assessment_id)
    enrollments = list(item.enrollment_set.filter(archived=False).select_related("student").order_by("student__student_number"))
    existing = {grade.enrollment_id: grade for grade in m.Grade.objects.filter(assessment=assessment)}
    form = forms.Form(request.POST or None)
    for enrollment in enrollments:
        grade = existing.get(enrollment.pk)
        form.fields[f"g{enrollment.pk}"] = forms.DecimalField(
            min_value=0, max_value=assessment.maximum, max_digits=8, decimal_places=2, required=False,
            initial=grade.points if grade else None, label=enrollment.student.get_full_name())
        form.fields[f"v{enrollment.pk}"] = forms.IntegerField(
            min_value=0, widget=forms.HiddenInput, initial=grade.revision if grade else 0)
    if form.is_valid():
        changes = []
        for enrollment in enrollments:
            points = form.cleaned_data[f"g{enrollment.pk}"]
            revision = form.cleaned_data[f"v{enrollment.pk}"]
            current = existing.get(enrollment.pk)
            if points != (current.points if current else None) or revision != (current.revision if current else 0):
                changes.append((enrollment, points, revision))
        try:
            if changes:
                save_grades(request.user, item, assessment, changes)
            messages.success(request, _("%(count)s grade changes saved.") % {"count": len(changes)})
            return redirect("gradebook", pk=pk, assessment_id=assessment_id)
        except ValidationError as exc:
            form.add_error(None, ValidationError(exc.messages))
    entries = [(row, form[f"g{row.pk}"], form[f"v{row.pk}"]) for row in enrollments]
    return render(request, "gradebook.html", {"offering": item, "assessment": assessment, "form": form, "entries": entries})


EDITOR = {
    "assessment": (m.Assessment, ["name", "kind", "assessment_date", "maximum", "grading_weight"], gettext_lazy("Create assessment")),
    "learning": (m.LearningOutcome, ["code", "description", "archived"], gettext_lazy("Create learning outcome")),
    "assessment-weight": (m.AssessmentWeight, ["assessment", "learning", "weight"], gettext_lazy("Assessment → LO")),
    "outcome-weight": (m.OutcomeWeight, ["learning", "outcome", "weight"], gettext_lazy("LO → PO")),
    "course-weight": (m.CourseWeight, ["outcome", "weight"], gettext_lazy("Course contribution")),
}


def history_text(title):
    """The audit history is stored in English and translated when shown, whatever language the user reads."""
    with override("en"):
        return str(title)


def edit(request, model, fields, title, records, defaults, field_scopes, offering=None, enrollment_links=False):
    record_id = request.GET.get("edit", "")
    obj = get_object_or_404(records, pk=int(record_id)) if record_id.isdigit() else model(**defaults)
    form = forms.modelform_factory(model, fields=fields)(request.POST or None, instance=obj)
    for field in form.fields.values():
        if field.label:
            field.label = _(field.label)
        if field.help_text and isinstance(field.help_text, str):
            field.help_text = _(field.help_text)
    for name, queryset in field_scopes.items():
        if name in form.fields:
            form.fields[name].queryset = queryset
    if form.is_valid():
        try:
            with transaction.atomic():
                obj = form.save(commit=False)
                if model is m.Assessment and obj.pk:
                    original = m.Assessment.objects.select_for_update().get(pk=obj.pk)
                    if original.maximum != obj.maximum and original.grade_set.exists():
                        raise ValidationError(_("The maximum is fixed once grades have been recorded."))
                if model is m.Offering and obj.pk:
                    original = m.Offering.objects.select_for_update().get(pk=obj.pk)
                    if obj.course_id != original.course_id or obj.term_id != original.term_id:
                        if original.enrollment_set.exists() or original.assessment_set.exists():
                            raise ValidationError(_("Course and term are fixed when an offering has academic records."))
                before = {}
                if obj.pk:
                    original = model.objects.select_for_update().get(pk=obj.pk)
                    if model is m.Course and obj.department_id != original.department_id and original.offering_set.exists():
                        raise ValidationError(_("A course with offerings cannot move between departments."))
                    if model is m.ProgramOutcome and obj.department_id != original.department_id and (
                        original.courseweight_set.exists() or original.outcomeweight_set.exists()
                    ):
                        raise ValidationError(_("A mapped outcome cannot move between departments."))
                    if model is m.Enrollment and original.grade_set.exists() and (
                        original.offering_id != obj.offering_id or original.student_id != obj.student_id
                    ):
                        raise ValidationError(_("An enrollment with grades cannot move to another student or offering."))
                    before = {name: str(getattr(original, name)) for name in fields}
                obj.full_clean()
                obj.save()
                form.save_m2m()
                m.AuditLog.objects.create(actor=request.user, offering=offering, action=history_text(title),
                                          detail={"record": obj.pk, "entity": model._meta.label,
                                                  "before": before,
                                                  "after": {name: str(getattr(obj, name)) for name in fields}})
            messages.success(request, _("Configuration saved."))
            return redirect(request.path)
        except ValidationError as exc:
            form.add_error(None, ValidationError(exc.messages))
    entries = [(row, getattr(row, "weight", None)) for row in records]
    return render(request, "editor.html", {"offering": offering, "title": title, "form": form, "entries": entries,
                                           "enrollment_links": enrollment_links})


@login_required
def configure(request, pk, kind):
    if kind == "course-weight":
        item = get_object_or_404(contribution_offerings(request.user), pk=pk)
        return redirect("contribution-matrix", department_id=item.course.department_id)
    item = teaching_offering(request.user, pk)
    if kind not in EDITOR:
        raise Http404
    model, fields, title = EDITOR[kind]
    field = {"assessment-weight": "assessment__offering", "outcome-weight": "learning__offering"}.get(kind, "offering")
    return edit(request, model, fields, title, model.objects.filter(**{field: item}),
                {"offering": item} if field == "offering" else {}, {
                    "assessment": item.assessment_set.all(), "learning": item.learningoutcome_set.all(),
                    "outcome": m.ProgramOutcome.objects.filter(department=item.course.department),
                }, item)


@login_required
def department_settings(request, kind):
    user = request.user
    choices = {
        "course": (m.Course, ["code", "title", "credits", "ects", "archived"]), "term": (m.Term, ["name", "starts_on"]),
        "offering": (m.Offering, ["course", "term", "section"]),
        "outcome": (m.ProgramOutcome, ["number", "title", "description", "threshold", "archived"]),
        "enrollment": (m.Enrollment, ["offering", "student"]),
    }
    if user.role != "head" or not user.department_id or kind not in choices:
        raise Http404
    model, fields = choices[kind]
    defaults = {"department": user.department} if kind in ("course", "outcome") else {}
    records = managed_offerings(user) if kind == "offering" else model.objects.filter(**defaults)
    if kind == "enrollment":
        records = m.Enrollment.objects.filter(
            offering__course__department=user.department, student__department=user.department,
        ).select_related("offering__course", "offering__term", "student").order_by("student__username", "offering__course__code")
        if request.GET.get("edit") and request.GET["edit"].isdigit():
            row = get_object_or_404(records, pk=int(request.GET["edit"]))
            if request.method in ("GET", "HEAD"):
                return redirect("course-record", enrollment_id=row.pk)
            if row.grade_set.exists():
                raise Http404
    title = {
        "course": gettext_lazy("Manage course"), "term": gettext_lazy("Manage term"), "offering": gettext_lazy("Manage offering"),
        "outcome": gettext_lazy("Manage outcome"), "enrollment": gettext_lazy("Manage enrollment"),
    }[kind]
    return edit(request, model, fields, title, records, defaults, {
        "offering": managed_offerings(user),
        "student": m.User.objects.filter(department=user.department, role="student"),
        "course": m.Course.objects.filter(department=user.department),
        "instructors": m.User.objects.filter(department=user.department, role="instructor"),
    }, enrollment_links=kind == "enrollment")





@login_required
def account_profile(request):
    return render(request, "account_profile.html")
