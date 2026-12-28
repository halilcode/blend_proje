import hashlib
import logging
from collections import defaultdict
from decimal import Decimal

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.cache import cache
from django.db.models import Avg, Count
from django.http import Http404
from django.shortcuts import render
from django.utils.cache import patch_cache_control
from django.utils.translation import gettext as _

from . import models as m
from .policies import grade_scope, managed_offering, managed_offerings
from .report_pdf import fmt, render_pdf, score_section
from .scoring import course_scores, learning_scores, profile, profiles, weighted


logger = logging.getLogger(__name__)


def cached(key, build, seconds):
    """Read through the cache; when the cache server is down, answer from the database."""
    try:
        data = cache.get(key)
    except Exception:
        logger.warning("Cache unavailable, reading from the database.", exc_info=True)
        return build()
    if data is None:
        data = build()
        try:
            cache.set(key, data, seconds)
        except Exception:
            logger.warning("Cache write failed.", exc_info=True)
    return data


ANALYTICS_FILTERS = ("term", "course", "instructor", "outcome", "cohort")


def dashboard_data(request, include_risk=False):
    user = request.user
    if user.role != "head" or not user.department_id:
        raise Http404
    offerings = managed_offerings(user)
    terms = m.Term.objects.filter(offering__in=offerings).distinct().order_by("-starts_on")
    courses = m.Course.objects.filter(department=user.department).order_by("code")
    instructors = m.User.objects.filter(department=user.department, role="instructor").order_by("last_name")
    outcomes = m.ProgramOutcome.objects.filter(department=user.department)
    filters = {key: request.GET.get(key, "") for key in ANALYTICS_FILTERS}
    for name, field in [("term", "term_id"), ("course", "course_id"), ("instructor", "instructors__id")]:
        if filters[name].isdigit():
            offerings = offerings.filter(**{field: int(filters[name])})
    weights = list(m.CourseWeight.objects.filter(offering__in=offerings).select_related("offering__course"))
    contributors = defaultdict(list)
    for link in weights:
        contributors[link.outcome_id].append(link.offering.course.code)
    students = m.User.objects.filter(enrollment__offering__in=offerings, role="student", department=user.department).distinct()
    cohorts = list(students.exclude(cohort="").order_by("cohort").values_list("cohort", flat=True).distinct())
    if filters["cohort"]:
        students = students.filter(cohort=filters["cohort"])
    ids = list(offerings.values_list("pk", flat=True))
    values = defaultdict(list)
    by_student = profiles(students, offering_ids=ids)
    for scores in by_student.values():
        for key, score in scores.items():
            if score.value is not None:
                values[key].append(score.value)
    displayed = outcomes.filter(pk=int(filters["outcome"])) if filters["outcome"].isdigit() else outcomes
    results = []
    for po in displayed:
        scores = values[po.pk]
        courses_for_po = sorted(set(contributors[po.pk]))
        results.append({
            "po": po, "mean": sum(scores) / len(scores) if scores else None, "count": len(scores),
            "achieved": sum(value >= po.threshold for value in scores),
            "contributors": courses_for_po, "gap": len(courses_for_po) < 2,
        })
    matrix_columns = list(offerings.order_by("course__code", "term__starts_on", "section"))
    weight_lookup = {(link.offering_id, link.outcome_id): link.weight for link in weights}
    matrix = [(row["po"], [weight_lookup.get((offering.pk, row["po"].pk)) for offering in matrix_columns])
              for row in results]
    term_comparison = []
    selected = {row["po"].pk for row in results}
    for term in terms:
        term_ids = list(offerings.filter(term=term).values_list("pk", flat=True))
        term_profiles = profiles(students, offering_ids=term_ids)
        measured_profiles = []
        for scores in term_profiles.values():
            observed = [score.value for key, score in scores.items() if key in selected and score.value is not None]
            if observed:
                measured_profiles.append(sum(observed) / len(observed))
        mean = sum(measured_profiles) / len(measured_profiles) if measured_profiles else None
        term_comparison.append((term, mean, len(measured_profiles)))
    risk = []
    course_breakdown = []
    if include_risk:
        targets = {row["po"].pk: row["po"] for row in results}
        for offering in matrix_columns:
            course_profiles = profiles(students, offering_ids=[offering.pk])
            course_means = []
            for scores in course_profiles.values():
                observed = [score.value for key, score in scores.items() if key in targets and score.value is not None]
                if observed:
                    course_means.append(sum(observed) / len(observed))
            mapped = sum(weight_lookup.get((offering.pk, key)) is not None for key in targets)
            mean = sum(course_means) / len(course_means) if course_means else None
            course_breakdown.append((str(offering), mapped, len(course_means), fmt(mean)))
        for student in students.order_by("student_number", "pk"):
            below = [(targets[key].number, score.value) for key, score in by_student[student.pk].items()
                     if key in targets and score.value is not None and score.value < targets[key].threshold]
            if below:
                risk.append((student.student_number or _("Student %(number)s") % {"number": student.pk},
                             ", ".join(f"PO {number} ({fmt(value)})" for number, value in sorted(below))))
    return {
        "risk": risk, "course_breakdown": course_breakdown,
        "results": results, "term_comparison": term_comparison, "matrix_columns": matrix_columns, "matrix": matrix, "students": students.count(), "offerings": len(ids),
        "active_courses": offerings.filter(course__archived=False).values("course_id").distinct().count(),
        "instructor_count": instructors.count(),
        "active_instructor_count": instructors.filter(is_active=True).count(),
        "active_student_count": students.filter(is_active=True).count(),
        "unassigned_count": offerings.filter(instructors__isnull=True).count(),
        "measured": sum(row["count"] > 0 for row in results), "filters": filters,
        "terms": terms, "courses": courses, "instructors": instructors, "outcomes": outcomes, "cohorts": cohorts,
        "unmapped": m.Assessment.objects.filter(offering__in=offerings, lo_weights__isnull=True).count(),
        "missing_learning": offerings.filter(learningoutcome__isnull=True).count(),
    }


@login_required
def analytics(request):
    if request.user.role != "head" or not request.user.department_id:
        raise Http404
    if settings.ANALYTICS_CACHE_SECONDS:
        filters = tuple(request.GET.get(key, "") for key in ANALYTICS_FILTERS)
        fingerprint = hashlib.sha256(repr(filters).encode()).hexdigest()
        key = f"analytics:v1:{request.user.pk}:{request.user.department_id}:{fingerprint}"
        data = cached(key, lambda: dashboard_data(request), settings.ANALYTICS_CACHE_SECONDS)
    else:
        data = dashboard_data(request)
    response = render(request, "analytics.html", data)
    patch_cache_control(response, private=True, no_store=True)
    return response


@login_required
def personal_report(request):
    user = request.user
    if user.role != "student" or user.is_superuser:
        raise Http404
    term_id = request.GET.get("term", "")
    term = m.Term.objects.filter(pk=int(term_id), offering__enrollment__student=user).first() if term_id.isdigit() else None
    scores = profile(user, term_id=term.pk if term else None)
    rows = []
    for po in m.ProgramOutcome.objects.filter(department_id=user.department_id):
        score = scores.get(po.pk, weighted(()))
        rows.append((str(po), score.value, _("Coverage %(coverage)s. Active weight %(weight)s.") % {"coverage": f"{score.coverage:.0%}", "weight": score.denominator}))
    progress = []
    terms = m.Term.objects.filter(offering__enrollment__student=user).distinct().order_by("starts_on")
    for item in terms:
        observed = [score.value for score in profile(user, term_id=item.pk).values() if score.value is not None]
        progress.append((str(item), sum(observed) / len(observed) if observed else None,
                         _("%(count)s measured outcomes") % {"count": len(observed)}))
    return render_pdf(_("Individual performance"), user.get_full_name() or user.username, str(term or _("All academic terms")), [
        score_section(_("Program Outcomes"), _("Outcome"), rows,
                      _("Program outcomes combine measured course scores using configured contribution weights.")),
        score_section(_("Semester trend"), _("Semester"), progress,
                      _("Mean of measured outcomes within each semester."))
    ])


@login_required
def course_report(request, pk):
    offering = managed_offering(request.user, pk)
    visible = grade_scope(request.user).filter(assessment__offering=offering, assessment__published=True)
    data = visible.values("assessment__name", "assessment__maximum").annotate(mean=Avg("points"), count=Count("pk"))
    assessment_rows = [(item["assessment__name"], item["mean"] * Decimal(100) / item["assessment__maximum"],
                        _("%(count)s graded enrollments") % {"count": item["count"]}) for item in data]
    enrollments = offering.enrollment_set.all()
    if request.user.role == "head" and not request.user.is_superuser:
        enrollments = enrollments.filter(student__department_id=request.user.department_id)
    grade_values = {(enrollment_id, assessment_id): points
                    for enrollment_id, assessment_id, points in visible.values_list("enrollment_id", "assessment_id", "points")}
    assessment_links = list(m.AssessmentWeight.objects.filter(learning__offering=offering).select_related("learning", "assessment"))
    outcome_links = list(m.OutcomeWeight.objects.filter(learning__offering=offering).select_related("learning"))
    lo_values, po_values = defaultdict(list), defaultdict(list)
    for enrollment in enrollments:
        for values, scores in (
            (lo_values, learning_scores(enrollment, grade_values, assessment_links, {})),
            (po_values, course_scores(enrollment, grade_values, assessment_links, outcome_links, {})),
        ):
            for key, score in scores.items():
                if score.value is not None:
                    values[key].append(score.value)

    def results(items, values):
        return [(str(item), sum(values[item.pk]) / len(values[item.pk]) if values[item.pk] else None,
                 _("%(count)s measured enrollments") % {"count": len(values[item.pk])}) for item in items]

    outcomes = m.ProgramOutcome.objects.filter(pk__in={link.outcome_id for link in outcome_links})
    return render_pdf(_("Course performance"), str(offering.course), str(offering.term), [
        score_section(_("Assessment results"), _("Assessment"), assessment_rows, _("Published points normalized to 100.")),
        score_section(_("Learning Outcomes"), _("Learning outcome"), results(offering.learningoutcome_set.all(), lo_values),
                      _("Means of measured student outcomes. Missing evidence is excluded.")),
        score_section(_("Program Outcomes"), _("Program outcome"), results(outcomes, po_values),
                      _("Course-level program outcomes before cross-course contribution weights.")),
    ])


@login_required
def department_report(request):
    data = dashboard_data(request, include_risk=True)
    rows = [(str(row["po"]), row["mean"], _("%(count)s measured. %(achieved)s met threshold.") % {"count": row["count"], "achieved": row["achieved"]})
            for row in data["results"]]
    term = data["terms"].filter(pk=int(data["filters"]["term"])).first() if data["filters"]["term"].isdigit() else None
    trend = [(str(item), value, _("%(count)s measured students") % {"count": count}) for item, value, count in data["term_comparison"]]
    matrix = [[str(po), " · ".join(
        f"{offer.course.code} / {offer.term.name} / {offer.section}: {weight}"
        for offer, weight in zip(data["matrix_columns"], weights) if weight is not None
    ) or "—"] for po, weights in data["matrix"]]
    context = _("%(scope)s · %(students)s students · %(offerings)s course offerings") % {
        "scope": term or _("All academic terms"), "students": data["students"], "offerings": data["offerings"],
    }
    return render_pdf(_("Department outcome performance"), str(request.user.department), context, [
        score_section(_("Outcome achievement"), _("Outcome"), rows, _("Each student is counted once per program outcome.")),
        score_section(_("Semester trend"), _("Semester"), trend, _("Mean of measured student profiles per semester.")),
        (_("Course breakdown"), [_("Course offering"), _("Mapped outcomes"), _("Measured students"), _("Mean / 100")],
         data["course_breakdown"], _("Each measured student contributes one mean across the selected outcomes."), []),
        (_("Contribution matrix"), [_("Outcome"), _("Course offering and weight (1–5)")], matrix, "", []),
        (_("Students below threshold"), [_("Student number"), _("Measured outcomes below threshold")], data["risk"],
         _("Restricted to this department and current filters. Missing scores are excluded."), []),
    ])
