from datetime import timedelta

from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from academics import models as m
from academics.presence import activity_policy


class Command(BaseCommand):
    help = "Purge course and platform activity outside the configured retention window."

    @transaction.atomic
    def handle(self, *args, **options):
        policy = activity_policy()
        at = timezone.now()
        cutoff = at - timedelta(days=policy.retention_days)
        earliest_day = timezone.localtime(at).date() - timedelta(days=policy.retention_days - 1)
        days, _ = m.CourseDailyActivity.objects.filter(activity_date__lt=earliest_day).delete()
        courses, _ = m.CourseActivity.objects.filter(last_interaction_at__lt=cutoff).delete()
        m.CourseActivity.objects.filter(first_accessed_at__lt=cutoff).update(first_accessed_at=None)
        m.CourseActivity.objects.filter(last_accessed_at__lt=cutoff).update(last_accessed_at=None)
        accounts = m.UserPresence.objects.filter(last_active_at__lt=cutoff).update(
            last_active_at=None, last_heartbeat_at=None,
        )
        self.stdout.write(f"Purged {days} daily rows and {courses} course histories; cleared {accounts} platform timestamps.")

