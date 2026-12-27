from django.conf import settings
from django.core.mail import send_mass_mail
from django.utils.translation import gettext as _

from .models import Grade, ProgramOutcome, User
from .scoring import profiles


def notify_grade_publication(assessment):
    if not settings.GRADE_EMAIL_ENABLED:
        return
    addresses = Grade.objects.filter(assessment=assessment, enrollment__archived=False,
                                      enrollment__student__is_active=True).exclude(
        enrollment__student__email="",
    ).values_list("enrollment__student__email", flat=True).distinct()
    messages = [
        (_("Outcomia · Assessment grades published"),
         _("Grades for %(assessment)s (%(course)s) have been published. Sign in to Outcomia to view your grade.") % {"assessment": assessment.name, "course": assessment.offering.course.code},
         settings.DEFAULT_FROM_EMAIL, [email]) for email in addresses
    ]
    if messages:
        send_mass_mail(messages, fail_silently=False)

def threshold_snapshot(assessment, changed_enrollments=None):
    """Return measured, below-threshold outcomes in the assessment term."""
    recipients = User.objects.filter(
        enrollment__offering_id=assessment.offering_id, enrollment__archived=False,
        is_active=True, role=User.Role.STUDENT, department__isnull=False,
    ).exclude(email="")
    if changed_enrollments is None:
        recipients = recipients.filter(pk__in=Grade.objects.filter(
            assessment=assessment, enrollment__archived=False,
        ).values("enrollment__student_id"))
    else:
        recipients = recipients.filter(enrollment__pk__in=changed_enrollments)
    recipients = list(recipients.distinct())
    if not recipients:
        return {}
    thresholds = {
        (outcome.department_id, outcome.pk): outcome.threshold
        for outcome in ProgramOutcome.objects.filter(
            department_id__in={student.department_id for student in recipients}, archived=False,
        )
    }
    scores = profiles(recipients, term_id=assessment.offering.term_id)
    return {
        student.pk: (
            student.email,
            {key for key, score in scores[student.pk].items()
             if score.value is not None and (student.department_id, key) in thresholds
             and score.value < thresholds[student.department_id, key]},
        )
        for student in recipients
    }


def notify_threshold_crossings(before, after):
    messages = [
        (
            _("Outcomia · Program outcome needs attention"),
            _("One or more program outcomes fell below the configured threshold. Sign in to review your published results."),
            settings.DEFAULT_FROM_EMAIL,
            [email],
        )
        for student, (email, outcomes) in after.items()
        if outcomes - before.get(student, (None, set()))[1]
    ]
    if messages:
        send_mass_mail(messages, fail_silently=False)
