"""Authorized course directories, engagement reports and privacy controls."""

from datetime import timedelta

from django import forms
from django.contrib.auth.decorators import login_required
from django.core.exceptions import PermissionDenied
from django.core.paginator import Paginator
from django.db.models import Count, Exists, OuterRef, Q, Subquery
from django.db.models.functions import TruncWeek
from django.http import Http404, HttpResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _, gettext_lazy
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from . import models as m
from .policies import is_admin, is_student, participant_offerings
from .presence import (
    STATUS,
    ONLINE_WINDOW, activity_policy, filter_roster, participants_for, peer_visibility, presence_status,
    public_participant, record_interaction, roster_counts,
)




def overview_link(user, offering):
    if is_student(user):
        enrollment = m.Enrollment.objects.filter(offering=offering, student=user, archived=False).first()
        if enrollment:
            return reverse("course-record", args=[enrollment.pk])
    return reverse("offering", args=[offering.pk])


def can_review(user):
    return is_admin(user) or user.role in {m.User.Role.INSTRUCTOR, m.User.Role.HEAD}


def roster_context(user, offering, at=None):
    at = at or timezone.now()
    policy = activity_policy()
    people = participants_for(user, offering, policy, at)
    counts = roster_counts(people, at)
    initials = [public_participant(row, at)["initials"] for row in
                people.order_by("group_order", "last_name", "first_name", "pk")[:5]]
    return {
        "offering": offering, "counts": counts, "initials": initials,
        "remaining": max(counts["total"] - len(initials), 0),
        "show_status": not is_student(user) or peer_visibility(user, policy),
        "can_review": can_review(user), "overview": overview_link(user, offering),
    }


def course_participant_scope(request, pk):
    if not request.user.is_active:
        raise Http404
    return get_object_or_404(participant_offerings(request.user).select_related("course", "term"), pk=pk)


@require_POST
@never_cache
def heartbeat(request):
    if not request.user.is_authenticated or not request.user.is_active:
        return HttpResponse(status=401)
    kind = request.POST.get("kind")
    if kind not in {"navigate", "interact"}:
        return HttpResponse(status=400)
    offering = None
    course_id = request.POST.get("offering", "")
    if course_id:
        if not course_id.isascii() or not course_id.isdigit() or len(course_id) > 18:
            return HttpResponse(status=400)
        offering = course_participant_scope(request, int(course_id))
    record_interaction(request.user, offering, navigation=kind == "navigate")
    return HttpResponse(status=204)


@login_required
@never_cache
def directory(request, pk):
    offering = course_participant_scope(request, pk)
    policy, at = activity_policy(), timezone.now()
    people = participants_for(request.user, offering, policy, at)
    counts = roster_counts(people, at)
    page = Paginator(filter_roster(people, request.user, request.GET, at), 20).get_page(request.GET.get("page"))
    rows = [public_participant(row, at) for row in page.object_list]
    params = request.GET.copy()
    params.pop("page", None)
    context = {
        "offering": offering, "counts": counts, "page": page, "rows": rows,
        "params": params.urlencode(), "statuses": STATUS, "can_review": can_review(request.user),
        "show_status": not is_student(request.user) or peer_visibility(request.user, policy),
        "overview": overview_link(request.user, offering),
        "show_course_time": not is_student(request.user) or peer_visibility(request.user, policy),
    }
    return render(request, "participants.html", context)


@login_required
@never_cache
def participant_profile(request, pk, user_id):
    offering = course_participant_scope(request, pk)
    at = timezone.now()
    queryset = participants_for(request.user, offering, activity_policy(), at)
    row = public_participant(get_object_or_404(queryset, pk=user_id), at)
    data = {"participant": row, "offering": offering, "status": STATUS.get(row["status"], "")}
    if request.headers.get("X-Participant-Drawer") == "1":
        return render(request, "participant_details.html", data)
    return render(request, "participant_profile.html", data)


class PreferencesForm(forms.Form):
    show_online = forms.BooleanField(required=False, label=gettext_lazy("Show my online status"))
    share_last_seen = forms.BooleanField(required=False, label=gettext_lazy("Show my last course activity to classmates"))
    hide_peer_presence = forms.BooleanField(required=False, label=gettext_lazy("Hide classmates’ activity and hide mine from them"))


@login_required
@never_cache
def privacy(request):
    prefs = m.UserPresence.objects.filter(user=request.user).first()
    policy, at = activity_policy(), timezone.now()
    initial = {name: getattr(prefs, name, False) for name in PreferencesForm.base_fields}
    form = PreferencesForm(request.POST if request.method == "POST" else None, initial=initial)
    if form.is_valid():
        m.UserPresence.objects.update_or_create(user=request.user, defaults=form.cleaned_data)
        return redirect("activity-privacy")
    active = prefs.last_active_at if prefs else None
    if active and active < at - timedelta(days=policy.retention_days):
        active = None
    course_rows = m.CourseActivity.objects.filter(
        user=request.user, offering__in=participant_offerings(request.user),
        last_interaction_at__gte=at - timedelta(days=policy.retention_days),
    ).select_related("offering__course", "offering__term").order_by("-last_interaction_at")
    return render(request, "activity_privacy.html", {
        "form": form, "policy": policy, "platform_at": active, "status": STATUS[presence_status(active, at)],
        "course_page": Paginator(course_rows, 15).get_page(request.GET.get("page")),
    })


class ActivityPolicyForm(forms.ModelForm):
    class Meta:
        model = m.ActivityPolicy
        fields = ["peer_sharing_enabled", "retention_days"]
        labels = {"peer_sharing_enabled": gettext_lazy("Allow classmates to opt in to sharing activity"),
                  "retention_days": gettext_lazy("Activity retention in days")}


@login_required
@never_cache
def administration(request):
    if not is_admin(request.user):
        raise PermissionDenied
    policy, at = activity_policy(), timezone.now()
    form = ActivityPolicyForm(request.POST if request.method == "POST" else None, instance=policy)
    if form.is_valid():
        form.save()
        return redirect("activity-administration")
    people = m.UserPresence.objects.filter(
        last_active_at__gte=at - timedelta(days=policy.retention_days),
    ).select_related("user__department").order_by("-last_active_at", "user_id")
    q = request.GET.get("q", "").strip()[:100]
    if q:
        people = people.filter(Q(user__first_name__icontains=q) | Q(user__last_name__icontains=q) | Q(user__username__icontains=q))
    return render(request, "activity_administration.html", {
        "form": form, "page": Paginator(people, 20).get_page(request.GET.get("page")), "q": q,
        "visible_online": people.filter(user__is_active=True, show_online=True, last_active_at__gte=at-ONLINE_WINDOW).count(),
    })


def student_activity(user, offerings):
    rows = m.Enrollment.objects.filter(
        offering__in=offerings, archived=False, student__role=m.User.Role.STUDENT,
    )
    if user.role == m.User.Role.HEAD and not is_admin(user):
        rows = rows.filter(student__department_id=user.department_id)
    return rows


def course_metrics(user, offerings, days_to_show=28):
    at = timezone.now()
    today = timezone.localtime(at).date()
    first_week = today - timedelta(days=6)
    policy = activity_policy()
    enrollments = student_activity(user, offerings)
    # Matching both keys avoids counting activity for an archived or different enrollment.
    matching = enrollments.filter(offering_id=OuterRef("offering_id"), student_id=OuterRef("user_id"))
    selected = m.CourseDailyActivity.objects.filter(
        offering__in=offerings, activity_date__gte=today - timedelta(days=policy.retention_days - 1),
    ).filter(Exists(matching))
    start = max(today - timedelta(days=days_to_show - 1), today - timedelta(days=policy.retention_days - 1))
    # Start the chart at the first retained record for this cohort.
    first = selected.values_list("activity_date", flat=True).order_by("activity_date").first()
    days, weeks = [], []
    if first:
        start = max(start, first)
        grouped = dict(selected.filter(activity_date__gte=start).values("activity_date")
                       .annotate(total=Count("user", distinct=True)).values_list("activity_date", "total"))
        days = [(start + timedelta(days=offset), grouped.get(start + timedelta(days=offset), 0))
                for offset in range((today - start).days + 1)]
        weekly = dict(selected.filter(activity_date__gte=start).annotate(
            week=TruncWeek("activity_date"),
        ).values("week").annotate(total=Count("user", distinct=True)).values_list("week", "total"))
        cursor = start - timedelta(days=start.weekday())
        while cursor <= today:
            end = min(today, cursor + timedelta(days=6))
            weeks.append((max(start, cursor), end, weekly.get(cursor, 0)))
            cursor += timedelta(days=7)
    retained = m.CourseActivity.objects.filter(
        offering_id=OuterRef("offering_id"), user_id=OuterRef("student_id"),
        last_interaction_at__gte=at - timedelta(days=policy.retention_days),
    ).values("last_interaction_at")
    last = enrollments.annotate(last_course=Subquery(retained[:1])).aggregate(
        enrolled=Count("pk"),
        never=Count("pk", filter=Q(last_course__isnull=True)),
        inactive7=Count("pk", filter=Q(last_course__lt=at-timedelta(days=7))),
        inactive14=Count("pk", filter=Q(last_course__lt=at-timedelta(days=14))),
    )
    result = {**last, "today": selected.filter(activity_date=today).values("user_id").distinct().count(),
              "week": selected.filter(activity_date__gte=first_week).values("user_id").distinct().count()}
    return result, days, weeks


@login_required
@never_cache
def engagement(request, pk):
    offering = course_participant_scope(request, pk)
    if not can_review(request.user):
        raise Http404
    stats, days, weeks = course_metrics(request.user, m.Offering.objects.filter(pk=pk))
    return render(request, "course_engagement.html", {
        "offering": offering, "overview": overview_link(request.user, offering), "can_review": True,
        "stats": stats, "days": days, "weeks": weeks, "chart_max": max((total for _, total in days), default=1) or 1,
        "participation": [
            (_("Active in the last 7 days"), stats["week"]),
            (_("Previously active"), max(0, stats["enrolled"] - stats["never"] - stats["week"])),
            (_("No recorded access"), stats["never"]),
        ],
    })


@login_required
@never_cache
def department_engagement(request):
    user = request.user
    if user.role != m.User.Role.HEAD or not user.department_id:
        raise Http404
    at = timezone.now()
    today = timezone.localtime(at).date()
    offerings = participant_offerings(user)
    terms = m.Term.objects.filter(offering__in=offerings).distinct().order_by("-starts_on")
    chosen = request.GET.get("term", "")
    if chosen == "all":
        selected_term = None
    elif chosen.isascii() and chosen.isdigit() and len(chosen) <= 18:
        selected_term = get_object_or_404(terms, pk=int(chosen))
    else:
        selected_term = terms.filter(starts_on__lte=today).first() or terms.first()
    if selected_term:
        offerings = offerings.filter(term=selected_term)
    enrollments = student_activity(user, offerings)
    registered = dict(enrollments.values("offering_id").annotate(total=Count("pk")).values_list("offering_id", "total"))

    matching = enrollments.filter(offering_id=OuterRef("offering_id"), student_id=OuterRef("user_id"))
    weekly = dict(m.CourseDailyActivity.objects.filter(
        offering__in=offerings, activity_date__range=(today - timedelta(days=6), today),
    ).filter(Exists(matching)).values("offering_id").annotate(total=Count("user", distinct=True))
        .values_list("offering_id", "total"))
    tracked = set(m.CourseDailyActivity.objects.filter(
        offering__in=offerings, activity_date__gte=today - timedelta(days=activity_policy().retention_days - 1),
    ).filter(Exists(matching)).values_list("offering_id", flat=True).distinct())
    rows = []
    for offering in offerings.order_by("course__code", "-term__starts_on", "section"):
        total, active = registered.get(offering.pk, 0), weekly.get(offering.pk, 0)
        rate = round(100 * active / total) if total and offering.pk in tracked else None
        rows.append((offering, total, active, rate))
    return render(request, "department_engagement.html", {
        "rows": rows, "terms": terms, "selected_term": selected_term,
    })



@login_required
@never_cache
def course_status(request, pk):
    offering = course_participant_scope(request, pk)
    policy, at = activity_policy(), timezone.now()
    people = participants_for(request.user, offering, policy, at)
    raw_ids = request.GET.get("ids", "").split(",")[:20]
    ids = [int(key) for key in raw_ids if key.isascii() and key.isdigit() and len(key) <= 18]
    states = {}
    for row in people.filter(pk__in=ids):
        if row.can_show_presence:
            key = presence_status(row.visible_presence, at)
            states[str(row.pk)] = {"state": key, "label": str(STATUS[key])}
    response = {"participants": states}
    if not is_student(request.user) or peer_visibility(request.user, policy):
        response["online"] = people.filter(visible_presence__gte=at - ONLINE_WINDOW).count()
    return JsonResponse(response)

