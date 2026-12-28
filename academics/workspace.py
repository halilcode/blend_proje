"""Session-scoped academic changes and authorized workspace shortcuts."""

import hashlib
import json
from collections import defaultdict
from decimal import Decimal
from types import SimpleNamespace
from urllib.parse import urlencode

from django.conf import settings
from django.contrib.auth.decorators import login_required
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import redirect
from django.urls import reverse
from django.utils.timezone import localdate
from django.utils.translation import gettext as _, ngettext
from django.views.decorators.http import require_POST

from . import models as m
from .policies import grade_scope, is_admin, is_student, managed_offerings
from .scoring import learning_scores, profile

PREVIEW_TIMES = {"morning", "afternoon", "evening", "night"}


def role_scope(user):
    return ["admin" if is_admin(user) else user.role, user.department_id]


def student_records(user, term_id=None):
    enrollments = m.Enrollment.objects.filter(student=user).select_related("offering__course", "offering__term")
    if term_id:
        enrollments = enrollments.filter(offering__term_id=term_id)
    enrolled = list(enrollments)
    offering_ids = [row.offering_id for row in enrolled]
    grades = grade_scope(user).filter(enrollment__in=enrolled).select_related("assessment", "enrollment__offering__course")
    links = list(m.AssessmentWeight.objects.filter(learning__offering_id__in=offering_ids).select_related("learning", "assessment"))
    return enrolled, list(grades), links


def student_snapshot(user, records, scores=None):
    enrollments, grades, links = records
    offering_ids = [row.offering_id for row in enrollments]
    curriculum = [
        settings.RETAKE_POLICY,
        sorted((row.pk, row.offering_id, row.archived, row.offering.term_id, row.offering.term.starts_on.isoformat(),
                row.offering.course_id) for row in enrollments),
        sorted((row.learning_id, row.assessment_id, str(row.weight), str(row.assessment.maximum),
                row.learning.archived) for row in links),
        list(m.OutcomeWeight.objects.filter(learning__offering_id__in=offering_ids)
             .order_by("learning_id", "outcome_id").values_list("learning_id", "outcome_id", "weight")),
        list(m.CourseWeight.objects.filter(offering_id__in=offering_ids)
             .order_by("offering_id", "outcome_id").values_list("offering_id", "outcome_id", "weight")),
        list(m.ProgramOutcome.objects.filter(department_id=user.department_id)
             .order_by("pk").values_list("pk", "archived")),
    ]
    grade_values = {(row.enrollment_id, row.assessment_id): row.points for row in grades}
    by_offering = defaultdict(list)
    for link in links:
        by_offering[link.learning.offering_id].append(link)
    measured_learning = {}
    for enrollment in enrollments:
        measured_learning[str(enrollment.pk)] = [
            key for key, score in learning_scores(enrollment, grade_values, by_offering[enrollment.offering_id], {}).items()
            if score.value is not None
        ]
    scores = scores if scores is not None else profile(user)
    return {
        "scope": role_scope(user),
        "grades": {str(row.pk): [row.revision, str(row.points)] for row in grades},
        "enrollments": {str(row.pk): row.archived for row in enrollments},
        "learning": measured_learning,
        "scores": {str(key): str(score.value) for key, score in scores.items() if score.value is not None},
        "curriculum": hashlib.sha256(json.dumps(curriculum, default=str).encode()).hexdigest(),
    }


def head_configuration(user):
    scope = managed_offerings(user)
    fields = [
        (scope, ("pk", "course_id", "term_id", "term__starts_on", "course__archived")),
        (m.Enrollment.objects.filter(offering__in=scope, student__department_id=user.department_id),
         ("pk", "offering_id", "student_id", "archived", "student__cohort")),
        (m.AssessmentWeight.objects.filter(learning__offering__in=scope),
         ("learning_id", "assessment_id", "weight", "assessment__maximum")),
        (m.OutcomeWeight.objects.filter(learning__offering__in=scope), ("learning_id", "outcome_id", "weight")),
        (m.CourseWeight.objects.filter(offering__in=scope), ("offering_id", "outcome_id", "weight")),
    ]
    config = [list(query.order_by("pk").values_list(*columns)) for query, columns in fields]
    return hashlib.sha256(json.dumps([settings.RETAKE_POLICY, config], default=str).encode()).hexdigest()


def capture_snapshot(user):
    if is_student(user):
        return student_snapshot(user, student_records(user))
    if user.role == "head" and user.department_id and not is_admin(user):
        from .reporting import dashboard_data

        stats = dashboard_data(SimpleNamespace(user=user, GET={}))
        return {
            "scope": role_scope(user), "configuration": head_configuration(user),
            "outcomes": {str(row["po"].pk): str(row["mean"]) for row in stats["results"] if row["mean"] is not None},
        }
    return {
        "scope": role_scope(user),
        "offerings": list(managed_offerings(user).values_list("pk", flat=True)) if user.role == "instructor" else [],
    }


def session_visit(request):
    key = request.session.get("dashboard_visit")
    if key:
        return m.DashboardVisit.objects.filter(user=request.user, pk=key).first()
    return None


def event(key, title, url, *, detail="", timestamp=None, kind="change"):
    return {"key": key, "title": title, "url": url, "detail": detail, "timestamp": timestamp, "kind": kind}


def student_events(user, visit, term_id, scores):
    records = student_records(user, term_id)
    enrollments, grades, _links = records
    old = visit.baseline
    comparable = old.get("scope") == role_scope(user)
    offering_ids = {row.offering_id for row in enrollments}
    published = {}
    if offering_ids:
        publication_logs = m.AuditLog.objects.filter(
            offering_id__in=offering_ids, action="Publication changed",
            created_at__gt=visit.previous_login_at, detail__published=True, detail__previous=False,
        ).order_by("created_at", "pk")
        for log in publication_logs:
            published[log.detail.get("assessment")] = log.created_at

    items = []
    for row in grades:
        former = old.get("grades", {}).get(str(row.pk)) if comparable else None
        was_published = published.get(row.assessment_id)
        new = former is None and (comparable or was_published and row.updated_at <= was_published)
        if not new and not (former and Decimal(former[1]) != row.points):
            continue
        items.append(event(
            f"grade:{row.pk}:{row.revision}:{was_published.isoformat() if was_published else ''}",
            _("%(course)s · %(assessment)s grade available") % {"course": row.enrollment.offering.course.code, "assessment": row.assessment.name}
            if new else _("%(course)s · %(assessment)s grade updated") % {"course": row.enrollment.offering.course.code, "assessment": row.assessment.name},
            reverse("course-record", args=[row.enrollment_id]),
            detail=f"{row.points:g} / {row.assessment.maximum:g}",
            timestamp=max(was_published, row.updated_at) if was_published else
            row.updated_at if row.updated_at > visit.previous_login_at else None,
            kind="grade" if new else "grade-update",
        ))

    if not comparable:
        return items
    current = student_snapshot(user, records, scores) if not term_id else None
    for enrollment in enrollments:
        previous_archived = old["enrollments"].get(str(enrollment.pk))
        if previous_archived == enrollment.archived or previous_archived is None and enrollment.archived:
            continue
        items.append(event(f"enrollment:{visit.pk}:{enrollment.pk}:{enrollment.archived}",
                           _("Enrollment updated") if previous_archived is not None else _("New course enrollment"),
                           reverse("course-record", args=[enrollment.pk]), detail=str(enrollment.offering),
                           kind="course"))

    if current is None:
        return items
    if current["scores"] and not old.get("scores"):
        items.append(event(f"report:{visit.pk}", _("Your measured performance report is ready"),
                           reverse("personal-report"), kind="report"))
    if current["curriculum"] != old.get("curriculum"):
        items.append(event(f"curriculum:{visit.pk}:{current['curriculum'][:20]}",
                           _("Academic configuration changed"), reverse("observatory"),
                           detail=_("Outcome changes are shown after a comparable visit."), kind="course"))
    else:
        outcomes = m.ProgramOutcome.objects.filter(department_id=user.department_id, archived=False)
        for outcome in outcomes:
            key = str(outcome.pk)
            if key not in old["scores"] or key not in current["scores"]:
                continue
            before, after = Decimal(old["scores"][key]), Decimal(current["scores"][key])
            if abs(after - before) < Decimal("0.1") or round(before, 1) == round(after, 1):
                continue
            delta = after - before
            items.append(event(f"score:{visit.pk}:{key}:{after:.2f}", _("PO%(number)s changed by %(delta)s points") % {
                "number": outcome.number, "delta": f"{delta:+.1f}",
            }, reverse("detail", args=[outcome.pk]),
                detail=_("%(before)s → %(after)s · All academic terms") % {"before": f"{before:.1f}", "after": f"{after:.1f}"},
                kind="score"))
    for enrollment in enrollments:
        key = str(enrollment.pk)
        added = set(current["learning"].get(key, ())) - set(old.get("learning", {}).get(key, ()))
        if added:
            items.append(event(f"learning:{visit.pk}:{key}:{','.join(map(str, sorted(added)))[:65]}",
                               _("New learning outcome results"), reverse("course-record", args=[enrollment.pk]),
                               detail=str(enrollment.offering), kind="learning"))
    return items


def staff_events(user, visit):
    role, department = role_scope(user)
    scope = managed_offerings(user)
    history = m.AuditLog.objects.filter(created_at__gt=visit.previous_login_at).select_related("offering__course")
    if role == "head":
        history = history.filter(Q(offering__in=scope) | Q(offering__isnull=True, detail__department=department)) if department else history.none()
    elif role == "instructor":
        history = history.filter(offering__in=scope)
    elif role != "admin":
        return []

    actions = {
        "User created": (_("New user account"), "manage-users", "new-user"),
        "Students enrolled": (_("Students enrolled"), "manage-associations", "enrollment"),
        "Enrollment status updated": (_("Enrollment status updated"), "audit-history", "enrollment"),
        "Instructor assignments updated": (_("Instructor assignments updated"), "manage-associations", "course"),
        "Grade import rejected": (_("Grade import requires review"), "import-history", "attention"),
        "Grade import committed": (_("Grade import completed"), "import-history", "change"),
        "Contribution matrix updated": (_("Contribution matrix updated"), "contribution-matrix", "course"),
        "Syllabus version saved": (_("Course syllabus updated"), "offering", "course"),
        "Create assessment": (_("Assessment configuration updated"), "offering", "course"),
        "Create learning outcome": (_("Learning outcomes updated"), "offering", "course"),
        "Publication changed": (_("Assessment results published"), "offering", "grade"),
        "Grades updated": (_("Grades updated"), "offering", "grade-update"),
    }
    items = []
    for log in history.order_by("-created_at", "-pk")[:400]:
        if role == "head" and (log.action in {"Grades updated", "Grade import rejected", "Grade import committed"} or
                               log.action == "Publication changed" and not log.detail.get("published")):
            continue
        if log.action == "Publication changed" and not log.detail.get("published"):
            continue
        title, route, kind = actions.get(log.action, (_("Academic configuration updated"), "audit-history", "change"))
        if role != "admin":
            route = ("contribution-matrix" if role == "head" and department and not log.offering_id else
                     "offering" if log.offering_id else "analytics")
        if route == "offering" and log.offering_id:
            url = reverse("offering", args=[log.offering_id])
        elif route == "contribution-matrix":
            department_id = department if role == "head" else log.detail.get("department")
            url = reverse(route, args=[department_id]) if department_id else reverse("audit-history")
        elif route == "manage-associations":
            url = reverse(route, args=["enrollments" if kind == "enrollment" else "instructors"])
        else:
            url = reverse(route)
        items.append(event(f"audit:{log.pk}", title, url, detail=log.offering.course.code if log.offering_id else "",
                           timestamp=log.created_at, kind=kind))
    if role == "instructor" and visit.baseline.get("scope") == role_scope(user):
        old = set(visit.baseline.get("offerings", ()))
        for offering in scope.exclude(pk__in=old):
            items.append(event(f"assignment:{visit.pk}:{offering.pk}", _("New course assignment"),
                               reverse("offering", args=[offering.pk]), detail=str(offering), kind="assignment"))
    return items


def head_comparison(user, visit, context):
    baseline = visit.baseline
    if baseline.get("scope") != role_scope(user) or any(context["filters"].values()):
        return []
    if baseline.get("configuration") != head_configuration(user):
        return []
    items = []
    for row in context["results"]:
        previous = baseline.get("outcomes", {}).get(str(row["po"].pk))
        current = row["mean"]
        if previous is None or current is None:
            continue
        before = Decimal(previous)
        if abs(current - before) < Decimal("0.1") or round(before, 1) == round(current, 1):
            continue
        items.append(event(
            f"department-score:{visit.pk}:{row['po'].pk}:{current:.2f}",
            _("Department PO%(number)s mean changed by %(delta)s points") % {
                "number": row["po"].number, "delta": f"{current - before:+.1f}",
            }, reverse("analytics") + f"?outcome={row['po'].pk}",
            detail=_("%(before)s → %(after)s · All academic terms") % {"before": f"{before:.1f}", "after": f"{current:.1f}"},
            kind="score",
        ))
    return items


def activity_items(request, visit, term_id=None, scores=None, context=None):
    if not visit or not visit.previous_login_at:
        return []
    items = (student_events(request.user, visit, term_id, scores) if is_student(request.user)
             else staff_events(request.user, visit))
    if role_scope(request.user)[0] == "head" and request.user.department_id and visit.baseline:
        if context is None:
            from .reporting import dashboard_data

            filters = {name: request.POST.get(name, "") for name in ("term", "outcome", "instructor", "cohort", "course")}
            context = dashboard_data(SimpleNamespace(user=request.user, GET=filters))
        items.extend(head_comparison(request.user, visit, context))
    return sorted(items, key=lambda row: (row["timestamp"] or visit.started_at, row["key"]), reverse=True)


def count_message(count, singular, plural):
    return ngettext(singular, plural, count) % {"count": count}


def summarize(items, remaining, context):
    categories = defaultdict(list)
    for item in items:
        categories[item["kind"]].append(item)
    messages = []
    counts = [
        ("attention", "%(count)s import requires review.", "%(count)s imports require review."),
        ("grade", "%(count)s new result is available.", "%(count)s new results are available."),
        ("assignment", "%(count)s course was assigned to you.", "%(count)s courses were assigned to you."),
        ("new-user", "%(count)s user account was created.", "%(count)s user accounts were created."),
        ("grade-update", "%(count)s grade was updated.", "%(count)s grades were updated."),
    ]
    for kind, single, multiple in counts:
        if categories[kind]:
            messages.append(count_message(len(categories[kind]), single, multiple))
    if categories["score"]:
        messages.append(categories["score"][0]["title"] + " · " + _("All academic terms"))
    if remaining:
        messages.append(remaining)
    if not messages and items:
        messages.append(count_message(len(items), "%(count)s update since your last visit.", "%(count)s updates since your last visit."))
    if not messages and context.get("strongest"):
        messages.append(_("Your strongest measured competency is %(title)s.") % {"title": context["strongest"][0].title})
    return messages[:2]


def role_content(user, context):
    role, _department = role_scope(user)
    term = (context.get("active_term") or context.get("current_term")) if role == "student" else None
    secondary = ""
    if role == "student":
        suffix = f"?term={context['term']}" if context.get("term") else ""
        actions = [(_("My grades"), reverse("my-grades")), (_("Open Observatory"), reverse("observatory") + suffix),
                   (_("Simulate grades"), reverse("simulate")), (_("Download PDF"), reverse("personal-report") + suffix)]
        intro = _("Explore your academic progress and see how your courses contribute to your competencies.")
        label = _("Competency profile")
    elif role == "instructor":
        offerings = context["offerings"]
        first = next(iter(offerings), None)
        if first:
            drafts = m.Grade.objects.filter(assessment__offering__in=offerings, assessment__published=False, enrollment__archived=False).count()
            if drafts:
                secondary = count_message(drafts, "%(count)s grade is awaiting publication.", "%(count)s grades are awaiting publication.")
            actions = [(_("Open gradebook"), reverse("grade-grid", args=[first.pk])),
                       (_("Manage assessments"), reverse("offering", args=[first.pk])),
                       (_("My courses"), "#assigned-offerings")]
            missing = next((value for label, value in context.get("overview", []) if label == _("Missing grade entries")), 0)
            if not secondary and missing:
                secondary = count_message(missing, "%(count)s grade entry is missing.", "%(count)s grade entries are missing.")
            term = first.term
        else:
            actions = [(_("My courses"), "#assigned-offerings")]
        intro = _("Manage your assigned courses, assessments and student learning outcomes.")
        label = _("Course workspace")
    elif role == "head":
        actions = [(_("Department analytics"), "#department-analytics"), (_("Grade Viewer"), reverse("department-grades"))]
        if user.department_id:
            actions.append((_("Contribution matrix"), reverse("contribution-matrix", args=[user.department_id])))
        query = urlencode({name: value for name, value in context["filters"].items() if value})
        actions.append((_("Accreditation PDF"), reverse("department-report") + (f"?{query}" if query else "")))
        results = context["results"]
        count = sum(row["mean"] is not None and row["mean"] < row["po"].threshold for row in results)
        if count:
            secondary = count_message(count, "%(count)s program outcome is below threshold.", "%(count)s program outcomes are below threshold.")
        term_id = context["filters"]["term"]
        term = next((row for row in context["terms"] if str(row.pk) == term_id), None) or next(iter(context["terms"]), None)
        intro = _("Explore curriculum coverage and monitor academic achievement across your department.")
        label = _("Outcome analytics")
    else:
        actions = [(_("Manage users"), reverse("manage-users")), (_("Assign instructors"), reverse("manage-associations", args=["instructors"])),
                   (_("Audit logs"), reverse("audit-history")), (_("Import history"), reverse("import-history"))]
        count = m.Offering.objects.filter(instructors__isnull=True).count()
        if count:
            secondary = count_message(count, "%(count)s course section is awaiting an instructor.",
                                      "%(count)s course sections are awaiting instructors.")
        intro = _("Manage accounts, academic assignments and system activity.")
        label = _("System Administration")
    current = term or m.Term.objects.filter(starts_on__lte=localdate()).order_by("-starts_on").first()
    return actions, intro, label, current, secondary


def workspace_data(context):
    request = context["request"]
    user = request.user
    visit = session_visit(request)
    term_id = context.get("term") if is_student(user) else None
    scores = {po.pk: score for po, score in context["outcomes"]} if is_student(user) and not term_id else None
    items = activity_items(request, visit, term_id, scores, context)
    actions, intro, label, term, secondary = role_content(user, context)
    seen = set(m.ActivityRead.objects.filter(user=user, event_key__in=[row["key"] for row in items]).values_list("event_key", flat=True))
    for row in items:
        row["read"] = row["key"] in seen
    page = Paginator(items, 12).get_page(request.GET.get("activity_page"))
    filters = request.GET.copy()
    filters.pop("activity_page", None)
    return {
        "name": user.first_name.strip() or user.get_username(),
        "initial": not (visit.previous_login_at if visit else user.last_login),
        "previous_login": visit.previous_login_at if visit else None,
        "messages": summarize(items, secondary, context),
        "actions": actions, "intro": intro, "label": label, "term": term, "department": user.department,
        "page": page, "unread": len(items) - len(seen), "filters": filters.urlencode(),
        "drawer_open": "activity_page" in request.GET, "term_id": term_id,
        "head_filters": context.get("filters", {}).items() if role_scope(user)[0] == "head" else (),
        "preview": request.GET.get("workspace_time") if settings.DEBUG and request.GET.get("workspace_time") in PREVIEW_TIMES else "",
    }


@login_required
@require_POST
def read_activity(request):
    visit = session_visit(request)
    term = request.POST.get("term", "")
    term = int(term) if term.isdigit() and len(term) <= 9 else None
    items = activity_items(request, visit, term)
    key = request.POST.get("event_key")
    matches = [row["key"] for row in items if key == "all" or key == row["key"]]
    if not matches and key != "all":
        return HttpResponse(status=404)
    m.ActivityRead.objects.bulk_create(
        [m.ActivityRead(user=request.user, event_key=event_key) for event_key in matches], ignore_conflicts=True,
    )
    if request.headers.get("X-Workspace-Activity") == "1":
        return HttpResponse(status=204)
    return redirect(f"{reverse('dashboard')}?activity_page=1")

