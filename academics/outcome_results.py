"""
Course × program outcome results of a department.

On PostgreSQL the per-enrollment scores are kept in a materialized view, because
calculating every student of a program on each visit gets slow. The view is a small
fact table (enrollment, outcome, score) with student, course, term and outcome keys.
SQLite has no materialized views, so there the scoring service calculates live.
"""

from collections import defaultdict
from dataclasses import dataclass
from decimal import Decimal
from time import perf_counter

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import connection
from django.http import Http404
from django.shortcuts import redirect, render
from django.utils import timezone
from django.utils.translation import gettext as _

from . import models as m
from .policies import managed_offerings
from .scoring import course_scores

VIEW = "academics_outcome_score"


@dataclass(frozen=True)
class Cell:
    mean: Decimal
    count: int  # measured enrollment × outcome scores
    below: int  # of those, under the outcome's threshold


def uses_view():
    return connection.vendor == "postgresql"


def refresh_scores():
    """Recalculate the view. CONCURRENTLY lets people keep reading the old rows meanwhile."""
    started = perf_counter()
    rows = 0
    if uses_view():
        with connection.cursor() as cursor:
            cursor.execute(f"REFRESH MATERIALIZED VIEW CONCURRENTLY {VIEW}")
            cursor.execute(f"SELECT COUNT(*) FROM {VIEW}")
            rows = cursor.fetchone()[0]
    return m.ScoreRefresh.objects.create(
        refreshed_at=timezone.now(), rows=rows, milliseconds=round((perf_counter() - started) * 1000))


def stored_results(department_id, offerings):
    """{(offering or None, outcome or None): Cell}. CUBE adds the row, column and grand totals (None)."""
    ids = list(offerings.values_list("pk", flat=True))
    with connection.cursor() as cursor:
        cursor.execute(f"""
            SELECT score.offering_id, score.outcome_id, AVG(score.value), COUNT(*),
                   COUNT(*) FILTER (WHERE score.value < outcome.threshold)
            FROM {VIEW} score
            JOIN academics_programoutcome outcome ON outcome.id = score.outcome_id
            WHERE score.offering_id = ANY(%s) AND score.student_department_id = %s
            GROUP BY CUBE (score.offering_id, score.outcome_id)
            HAVING COUNT(*) > 0
        """, [ids, department_id])
        return {(row[0], row[1]): Cell(*row[2:]) for row in cursor.fetchall()}


def live_results(department_id, offerings):
    """The same answer from the scoring service."""
    offerings = list(offerings)
    enrollments = list(m.Enrollment.objects.filter(offering__in=offerings, student__department_id=department_id))
    grades = {(row.enrollment_id, row.assessment_id): row.points for row in
              m.Grade.objects.filter(enrollment__in=enrollments, assessment__published=True)}
    assessment_links, outcome_links = defaultdict(list), defaultdict(list)
    for link in m.AssessmentWeight.objects.filter(learning__offering__in=offerings).select_related("assessment", "learning"):
        assessment_links[link.learning.offering_id].append(link)
    for link in m.OutcomeWeight.objects.filter(learning__offering__in=offerings).select_related("learning"):
        outcome_links[link.learning.offering_id].append(link)
    thresholds = dict(m.ProgramOutcome.objects.values_list("pk", "threshold"))
    values = defaultdict(list)
    for row in enrollments:
        scores = course_scores(row, grades, assessment_links[row.offering_id], outcome_links[row.offering_id], {})
        for outcome, score in scores.items():
            if score.value is not None:
                for key in ((row.offering_id, outcome), (row.offering_id, None), (None, outcome), (None, None)):
                    values[key].append((score.value, score.value < thresholds[outcome]))
    return {key: Cell(sum(value for value, _low in items) / len(items), len(items), sum(low for _value, low in items))
            for key, items in values.items()}


@login_required
def outcome_results(request):
    user = request.user
    if user.role != "head" or not user.department_id:
        raise Http404
    if request.method == "POST":
        done = refresh_scores()
        messages.success(request, _("Results refreshed in %(time)s ms.") % {"time": done.milliseconds})
        return redirect(request.get_full_path())
    offerings = managed_offerings(user).order_by("-term__starts_on", "course__code", "section")
    terms = m.Term.objects.filter(offering__in=offerings).distinct().order_by("-starts_on")
    term = request.GET.get("term", "")
    if term.isdigit():
        offerings = offerings.filter(term_id=int(term))
    outcomes = list(m.ProgramOutcome.objects.filter(department=user.department, archived=False))
    results = (stored_results if uses_view() else live_results)(user.department_id, offerings)
    rows = [(offering, [(results.get((offering.pk, po.pk)), po) for po in outcomes], results.get((offering.pk, None)))
            for offering in offerings]
    refreshed = m.ScoreRefresh.objects.order_by("-refreshed_at").first() if uses_view() else None
    changes = m.AuditLog.objects.filter(
        offering__course__department=user.department, created_at__gt=refreshed.refreshed_at).count() if refreshed else 0
    return render(request, "outcome_results.html", {
        "rows": rows, "outcomes": outcomes, "terms": terms, "term": term, "live": not uses_view(),
        "totals": [results.get((None, po.pk)) for po in outcomes], "overall": results.get((None, None)),
        "refreshed": refreshed, "changes": changes,
    })
