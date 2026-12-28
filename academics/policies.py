from django.shortcuts import get_object_or_404

from .models import Offering, User


def is_admin(user):
    return user.is_authenticated and user.is_active and (user.role == User.Role.ADMIN or user.is_superuser)


def is_student(user):
    return user.is_authenticated and user.is_active and user.role == User.Role.STUDENT and not user.is_superuser


def managed_offerings(user):
    """Staff read scope, including read-only department oversight."""
    offerings = Offering.objects.select_related("course", "term")
    if is_admin(user):
        return offerings
    if not user.is_authenticated or not user.is_active:
        return offerings.none()
    if user.role == User.Role.HEAD and user.department_id:
        return offerings.filter(course__department_id=user.department_id)
    if user.role == User.Role.INSTRUCTOR:
        return offerings.filter(instructors=user)
    return offerings.none()


def teaching_offerings(user):
    if is_admin(user) or (user.is_authenticated and user.role == User.Role.INSTRUCTOR):
        return managed_offerings(user)
    return Offering.objects.none()


def contribution_offerings(user):
    if is_admin(user) or (user.is_authenticated and user.role == User.Role.HEAD):
        return managed_offerings(user)
    return Offering.objects.none()


def managed_offering(user, pk):
    return get_object_or_404(managed_offerings(user), pk=pk)


def teaching_offering(user, pk):
    return get_object_or_404(teaching_offerings(user), pk=pk)


def can_edit_grade(user, offering):
    return teaching_offerings(user).filter(pk=offering.pk).exists()


def grade_scope(user):
    from .models import Grade

    if is_student(user):
        return Grade.objects.filter(enrollment__student=user, assessment__published=True)
    records = Grade.objects.filter(enrollment__offering__in=managed_offerings(user))
    if user.role == User.Role.HEAD and not is_admin(user):
        return records.filter(enrollment__student__department_id=user.department_id, assessment__published=True)
    return records


def participant_offerings(user):
    if is_student(user):
        return Offering.objects.filter(enrollment__student=user, enrollment__archived=False)
    return managed_offerings(user)

