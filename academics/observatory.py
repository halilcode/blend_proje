from collections import defaultdict

from django.contrib.auth.decorators import login_required
from django.db.models import Count, Q
from django.http import Http404, JsonResponse
from django.shortcuts import render
from django.urls import reverse
from django.utils.translation import gettext as _

from .models import Assessment, Offering, ProgramOutcome, Term, User
from .policies import managed_offerings
from .scoring import profile, weighted


def snapshot(student, term, outcomes, activity):
    scores = profile(student, term_id=term.pk if term else None)
    values = []
    for outcome in outcomes:
        score = scores.get(outcome.pk, weighted(()))
        evidence = []
        for course in score.evidence:
            assessments = {}
            for learning in course.source.evidence:
                if learning.source is None:
                    continue
                for assessment in learning.source.evidence:
                    assessments[assessment.label] = assessment.value
            evidence.append({"course": course.label, "assessments": list(assessments.items())})
        values.append({
            "id": outcome.pk, "number": outcome.number, "title": outcome.title, "value": score.value,
            "coverage": score.coverage, "provisional": score.provisional, "evidence": evidence,
            "url": reverse("detail", args=[outcome.pk]) + (f"?term={term.pk}" if term else ""),
        })
    measured = [item for item in values if item["value"] is not None]
    completed = sum(grade_count == count for count, grade_count in activity)
    return {
        "label": str(term) if term else _("All terms"), "id": term.pk if term else None, "outcomes": values,
        "mean": sum(item["value"] for item in measured) / len(measured) if measured else None,
        "strongest": max(measured, key=lambda item: item["value"], default=None),
        "weakest": min(measured, key=lambda item: item["value"], default=None),
        "measured": len(measured), "completeRecords": completed, "courseCount": len(activity),
    }


@login_required
def observatory(request):
    student = request.user
    if student.role != User.Role.STUDENT or student.is_superuser:
        raise Http404
    terms = list(Term.objects.filter(offering__enrollment__student=student).distinct().order_by("starts_on"))
    outcomes = list(ProgramOutcome.objects.filter(department=student.department).order_by("number"))
    counts = defaultdict(list)
    actual = Assessment.objects.filter(offering__enrollment__student=student).values(
        "offering_id", "offering__term_id"
    ).annotate(total=Count("pk", distinct=True), graded=Count(
        "pk", filter=Q(published=True, grade__enrollment__student=student), distinct=True,
    ))
    for row in actual:
        counts[row["offering__term_id"]].append((row["total"], row["graded"]))
    snapshots = [snapshot(student, term, outcomes, counts[term.pk]) for term in terms]
    snapshots = snapshots or [snapshot(student, None, outcomes, [])]
    return render(request, "observatory.html", {"snapshots": snapshots})



@login_required
def command_courses(request):
    user = request.user
    if user.role == User.Role.STUDENT and not user.is_superuser:
        offerings = Offering.objects.filter(enrollment__student=user).select_related("course", "term")

        def destination(offering):
            return reverse("dashboard") + f"?term={offering.term_id}#course-{offering.pk}"
    else:
        offerings = managed_offerings(user)

        def destination(offering):
            return reverse("offering", args=[offering.pk])

    entries = [
        {"title": f"{offering.course} · {offering.term} · {offering.section}", "url": destination(offering)}
        for offering in offerings.order_by("-term__starts_on", "course__code", "section")[:100]
    ]
    return JsonResponse({"courses": entries})
