from random import Random
from statistics import median
from time import perf_counter

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import connection, transaction

from academics import models as m
from academics.outcome_results import live_results, refresh_scores, stored_results


class Command(BaseCommand):
    help = "Time the course × outcome report on a large generated program, then roll everything back."

    def add_arguments(self, parser):
        parser.add_argument("--students", type=int, default=1000)
        parser.add_argument("--courses", type=int, default=20)

    def handle(self, *args, **options):
        if connection.vendor != "postgresql" or not settings.DEBUG:
            raise CommandError("Run this on a development PostgreSQL database.")
        with transaction.atomic():
            department = self.generate(options["students"], options["courses"])
            with connection.cursor() as cursor:
                cursor.execute("ANALYZE")
            offerings = m.Offering.objects.filter(course__department=department)
            grades = m.Grade.objects.filter(assessment__offering__in=offerings).count()
            self.stdout.write(f"{options['students']} students, {options['courses']} courses, {grades} grades")
            live, live_ms = self.timed(lambda: live_results(department.pk, offerings), 1)
            refresh, _ = self.timed(refresh_scores, 1)
            stored, stored_ms = self.timed(lambda: stored_results(department.pk, offerings), 9)
            assert live.keys() == stored.keys() and all(abs(live[key].mean - stored[key].mean) < 1e-9 for key in live)
            self.stdout.write(f"scoring service, live   {live_ms:9.1f} ms")
            self.stdout.write(f"materialized view, CUBE {stored_ms:9.1f} ms")
            self.stdout.write(f"refresh concurrently    {refresh.milliseconds:9.1f} ms for {refresh.rows} rows")
            self.stdout.write("Both reports are identical.")
            transaction.set_rollback(True)

    @staticmethod
    def timed(work, repeats):
        times = []
        for _ in range(repeats):
            started = perf_counter()
            result = work()
            times.append((perf_counter() - started) * 1000)
        return result, median(times)

    @staticmethod
    def generate(students, courses):
        rng = Random(321)
        department = m.Department.objects.create(name="Measurement")
        term = m.Term.objects.create(name="Measurement", starts_on="2001-01-01")
        outcomes = m.ProgramOutcome.objects.bulk_create(
            m.ProgramOutcome(department=department, number=n, title=f"PO {n}", description="-") for n in range(1, 12))
        people = m.User.objects.bulk_create(
            m.User(username=f"measure-{n}", department=department, student_number=f"M{n}") for n in range(students))
        for n in range(courses):
            course = m.Course.objects.create(department=department, code=f"M {n}", title="-")
            offering = m.Offering.objects.create(course=course, term=term)
            learning = m.LearningOutcome.objects.bulk_create(
                m.LearningOutcome(offering=offering, code=f"LO {i}", description="-") for i in range(1, 5))
            assessments = m.Assessment.objects.bulk_create(
                m.Assessment(offering=offering, name=f"A{i}", maximum=100, published=True) for i in range(5))
            m.AssessmentWeight.objects.bulk_create(
                m.AssessmentWeight(assessment=a, learning=lo, weight=rng.choice(("0.3", "0.5", "1")))
                for a in assessments for lo in rng.sample(learning, 2))
            m.OutcomeWeight.objects.bulk_create(
                m.OutcomeWeight(learning=lo, outcome=po, weight=rng.choice(("0.5", "1")))
                for lo in learning for po in rng.sample(outcomes, 2))
            enrollments = m.Enrollment.objects.bulk_create(
                m.Enrollment(offering=offering, student=s) for s in rng.sample(people, students // 2))
            m.Grade.objects.bulk_create((m.Grade(enrollment=e, assessment=a, points=rng.randint(30, 100))
                                         for e in enrollments for a in assessments), batch_size=5000)
        return department
