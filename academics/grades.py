from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import F
from django.utils.timezone import now
from django.utils.translation import gettext as _

from .models import Assessment, AuditLog, Enrollment, Grade, Offering
from .notifications import notify_threshold_crossings, threshold_snapshot
from .policies import can_edit_grade


@transaction.atomic
def save_grades(actor, offering, assessment, changes):
    Offering.objects.select_for_update().get(pk=offering.pk)
    if not can_edit_grade(actor, offering):
        raise PermissionDenied
    history = []
    assessment = Assessment.objects.select_for_update().get(pk=assessment.pk, offering=offering)
    check_threshold = settings.THRESHOLD_EMAIL_ENABLED and assessment.published
    if check_threshold:
        changes = list(changes)
        changed_enrollments = [row.pk for row, _, _ in changes]
        before = threshold_snapshot(assessment, changed_enrollments)
    for enrollment, points, revision in changes:
        if not Enrollment.objects.filter(pk=enrollment.pk, offering=offering, archived=False).exists():
            raise ValidationError(_("Enrollment is archived or belongs to another offering."))
        existing = Grade.objects.filter(enrollment=enrollment, assessment=assessment)
        prior = existing.values_list("points", flat=True).first()
        history.append({"enrollment": enrollment.pk, "before": str(prior) if prior is not None else None,
                        "after": str(points) if points is not None else None})
        if points is None:
            if revision and not existing.filter(revision=revision).delete()[0]:
                raise ValidationError(_("A grade changed. Refresh before trying again."))
            if not revision and existing.exists():
                raise ValidationError(_("A grade was added. Refresh before trying again."))
            continue
        grade = Grade(enrollment=enrollment, assessment=assessment, points=points)
        grade.full_clean(validate_unique=False, validate_constraints=False)
        if revision:
            if not existing.filter(revision=revision).update(points=points, revision=F("revision") + 1, updated_at=now()):
                raise ValidationError(_("A grade changed. Refresh before trying again."))
        else:
            if existing.exists():
                raise ValidationError(_("A grade was added. Refresh before trying again."))
            grade.save()
    AuditLog.objects.create(actor=actor, offering=offering, action="Grades updated",
                            detail={"assessment": assessment.pk, "rows": len(history), "changes": history})
    if check_threshold:
        after = threshold_snapshot(assessment, changed_enrollments)
        transaction.on_commit(lambda: notify_threshold_crossings(before, after), robust=True)
