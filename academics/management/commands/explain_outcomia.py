from django.core.management.base import BaseCommand, CommandError
from django.db import connection

from academics.models import Assessment, Enrollment, Grade, Offering


class Command(BaseCommand):
    help = "Explain the roster and published grade reads on the current PostgreSQL database."

    def add_arguments(self, parser):
        parser.add_argument("--offering-id", type=int)
        parser.add_argument("--assessment-id", type=int)

    def handle(self, *args, **options):
        if connection.vendor != "postgresql":
            raise CommandError("This command requires PostgreSQL.")

        offerings = Offering.objects.all()
        if options["offering_id"] is not None:
            offerings = offerings.filter(pk=options["offering_id"])
        offering = offerings.order_by("pk").first()
        if offering is None:
            raise CommandError("No matching offering. Seed the demo or pass an existing offering id.")

        assessments = Assessment.objects.filter(offering=offering, published=True)
        if options["assessment_id"] is not None:
            assessments = assessments.filter(pk=options["assessment_id"])
        assessment = assessments.order_by("pk").first()
        if assessment is None:
            raise CommandError("No matching published assessment in the selected offering.")

        roster = Enrollment.objects.filter(offering=offering)
        queries = {
            "Offering roster": roster.select_related("student").order_by("student__student_number"),
            "Published assessment grades": Grade.objects.filter(
                assessment=assessment, assessment__published=True,
            ).values_list("enrollment_id", "assessment_id", "points"),
            "Scoring service published grades": Grade.objects.filter(
                enrollment_id__in=list(roster.values_list("pk", flat=True)), assessment__published=True,
            ),
        }
        self.stdout.write(f"Offering {offering.pk}, published assessment {assessment.pk}")
        for title, queryset in queries.items():
            self.stdout.write(f"\n{title} ({queryset.count()} rows)")
            self.stdout.write(queryset.explain(analyze=True, buffers=True))
