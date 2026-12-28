"""Privacy-aware presence recording and course participant queries."""

from datetime import timedelta

from django.db import transaction
from django.db.models import Case, DateTimeField, Exists, F, IntegerField, OuterRef, Q, Subquery, Value, When
from django.db.models.functions import Lower
from django.utils import timezone
from django.utils.translation import gettext_lazy

from . import models as m
from .policies import is_admin, is_student

HEARTBEAT_GAP = timedelta(seconds=30)
ONLINE_WINDOW = timedelta(minutes=2)
AWAY_WINDOW = timedelta(minutes=10)


def activity_policy():
    return m.ActivityPolicy.objects.filter(pk=1).first() or m.ActivityPolicy()


def peer_visibility(viewer, policy):
    return policy.peer_sharing_enabled and not getattr(getattr(viewer, "presence", None), "hide_peer_presence", False)


STATUS = {"online": gettext_lazy("Online"), "away": gettext_lazy("Away"), "offline": gettext_lazy("Offline"),
          "never": gettext_lazy("Never active")}


def status_label(status):
    return STATUS.get(status, "")


def presence_status(value, at):
    if value is None:
        return "never"
    if value >= at - ONLINE_WINDOW:
        return "online"
    if value >= at - AWAY_WINDOW:
        return "away"
    return "offline"


@transaction.atomic
def record_interaction(user, offering=None, navigation=False, at=None):
    at = at or timezone.now()
    cutoff = at - HEARTBEAT_GAP
    m.UserPresence.objects.get_or_create(user=user)
    m.UserPresence.objects.filter(user=user).filter(
        Q(last_active_at__isnull=True) | Q(last_active_at__lte=cutoff)
    ).update(last_active_at=at, last_heartbeat_at=at)
    if offering is None:
        return
    activity, created = m.CourseActivity.objects.get_or_create(
        user=user, offering=offering,
        defaults={"first_accessed_at": at, "last_accessed_at": at, "last_interaction_at": at},
    )
    day = timezone.localtime(at).date()
    new_day = timezone.localtime(activity.last_interaction_at).date() != day
    if not created:
        eligible = m.CourseActivity.objects.filter(pk=activity.pk, last_interaction_at__lte=cutoff)
        if new_day:
            eligible = m.CourseActivity.objects.filter(pk=activity.pk, last_interaction_at__lt=at)
        eligible.update(last_interaction_at=at)
        if navigation:
            m.CourseActivity.objects.filter(pk=activity.pk).filter(
                Q(last_accessed_at__isnull=True) | Q(last_accessed_at__lte=cutoff)
            ).update(last_accessed_at=at)
            m.CourseActivity.objects.filter(pk=activity.pk, first_accessed_at__isnull=True).update(first_accessed_at=at)
    if created or new_day:
        m.CourseDailyActivity.objects.get_or_create(user=user, offering=offering, activity_date=day)


def participants_for(viewer, offering, policy, at):
    enrollment = m.Enrollment.objects.filter(offering=offering, archived=False, student_id=OuterRef("pk"))
    in_class = Q(role=m.User.Role.STUDENT, enrolled=True)
    if viewer.role == m.User.Role.HEAD and not is_admin(viewer):
        in_class &= Q(department_id=viewer.department_id)
    teachers = offering.instructors.values("pk")
    people = m.User.objects.annotate(enrolled=Exists(enrollment)).filter(
        Q(pk__in=teachers, role=m.User.Role.INSTRUCTOR) | in_class,
    ).select_related("department")
    self_scope = Q(pk=viewer.pk)
    permitted = Q(is_active=True, presence__show_online=True)
    peer_sharing = is_student(viewer) and peer_visibility(viewer, policy)
    peer_allowed = (
        Q(is_active=True, presence__share_last_seen=True, presence__hide_peer_presence=False)
        if peer_sharing else Q(pk__in=[])
    )
    if is_student(viewer):
        online = (permitted & Q(presence__hide_peer_presence=False) if peer_sharing else Q(pk__in=[])) | self_scope
        course_time = peer_allowed | self_scope
    else:
        online = permitted | self_scope
        course_time = Q(pk__isnull=False)
    retained = at - timedelta(days=policy.retention_days)
    last_course = m.CourseActivity.objects.filter(
        offering=offering, user_id=OuterRef("pk"), last_interaction_at__gte=retained,
    ).values("last_interaction_at")[:1]
    return people.annotate(
        group_order=Case(When(role=m.User.Role.INSTRUCTOR, then=Value(0)), default=Value(1), output_field=IntegerField()),
        can_show_presence=Case(When(online, then=Value(True)), default=Value(False)),
        can_show_course_time=Case(When(course_time, then=Value(True)), default=Value(False)),
        visible_presence=Case(When(online & Q(presence__last_active_at__gte=retained), then=F("presence__last_active_at")),
                              output_field=DateTimeField()),
        visible_course_time=Case(When(course_time, then=Subquery(last_course)), output_field=DateTimeField()),
    )


def roster_counts(people, at):
    from django.db.models import Count

    return people.aggregate(
        total=Count("pk"),
        students=Count("pk", filter=Q(role=m.User.Role.STUDENT)),
        instructors=Count("pk", filter=Q(role=m.User.Role.INSTRUCTOR)),
        online=Count("pk", filter=Q(visible_presence__gte=at - ONLINE_WINDOW)),
    )


def filter_roster(people, viewer, params, at):
    query = params.get("q", "").strip()[:100]
    if query:
        tokens = query.split()
        by_name = Q()
        for token in tokens:
            by_name &= Q(first_name__icontains=token) | Q(last_name__icontains=token) | Q(
                first_name="", last_name="", username__icontains=token,
            )
        if not is_student(viewer):
            by_name |= Q(student_number__icontains=query)
        people = people.filter(by_name)
    role = params.get("role")
    if role in {m.User.Role.STUDENT, m.User.Role.INSTRUCTOR}:
        people = people.filter(role=role)
    status = params.get("status")
    if status == "online":
        people = people.filter(visible_presence__gte=at - ONLINE_WINDOW)
    if status == "away":
        people = people.filter(visible_presence__lt=at - ONLINE_WINDOW, visible_presence__gte=at - AWAY_WINDOW)
    if status == "offline":
        people = people.filter(visible_presence__lt=at - AWAY_WINDOW)
    if status == "never":
        people = people.filter(can_show_presence=True, visible_presence__isnull=True)
    if not is_student(viewer):
        engagement = params.get("engagement")
        people = filter_engagement(people, engagement, at)
    ordering = [Lower("last_name"), Lower("first_name"), Lower("username"), "pk"]
    if params.get("sort") == "recent":
        ordering.insert(0, F("visible_course_time").desc(nulls_last=True))
    return people.order_by("group_order", *ordering)


def filter_engagement(people, selection, at):
    if selection == "never":
        return people.filter(role=m.User.Role.STUDENT, visible_course_time__isnull=True)
    days = {"inactive7": 7, "inactive14": 14}.get(selection)
    if days:
        return people.filter(role=m.User.Role.STUDENT, visible_course_time__lt=at - timedelta(days=days))
    return people


def public_participant(row, at):
    name = row.get_full_name() or row.username
    return {
        "id": row.pk,
        "name": name,
        "initials": "".join(word[0] for word in name.split()[:2]).upper(),
        "role": row.get_role_display(),
        "role_key": row.role,
        "department": str(row.department) if row.department_id else "",
        "status": presence_status(row.visible_presence, at) if row.can_show_presence else "",
        "status_label": status_label(presence_status(row.visible_presence, at)) if row.can_show_presence else "",
        "course_activity": row.visible_course_time,
        "can_show_course_time": row.can_show_course_time,
    }

